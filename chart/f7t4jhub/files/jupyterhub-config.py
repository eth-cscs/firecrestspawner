import asyncio
import json
import grp
import os
import requests
import secrets
import socket
import time
import firecrest
from firecrest.FirecrestException import HeaderException
from oauthenticator.generic import GenericOAuthenticator


def gen_hex_string(hex_strings_file, num_bytes=32, num_hex_strings=4):
    if os.path.isfile(hex_strings_file):
        with open(hex_strings_file) as fp:
            lines = fp.readlines()
            hex_strings = [line.strip() for line in lines]

    else:
        hex_strings = [secrets.token_hex(num_bytes)
                       for i in range(num_hex_strings)]
        with open(hex_strings_file, "w") as fp:
            for hex_string in hex_strings:
                print(hex_string, file=fp)

    return hex_strings


async def get_node_ip_from_output(spawner):
    """Custom function to fetch the ip of the node where
    the single-user server is running from the first line
    of the job's output file.

    This expects that `hostname -i` is called at the begining
    of the job.

    This function is called by the spawner once the job has started.
    The spawner class will pass `self` as the `spawner` argument.
    """
    while True:
        try:
            spawner.log.info(spawner.job['job_file_out'])
            client = await spawner.get_firecrest_client()
            spawner.log.info("firecREST: Running `client.head` "
                             "to fetch the ip")
            ip = await client.head(spawner.host,
                                   spawner.job['job_file_out'],
                                   lines='1')
            return ip.strip()
        except HeaderException as e:
            spawner.log.info("Spawner looking for the host IP in "
                             "the job's output")
            spawner.log.info(f"Job output file not available yet: {e}")
            time.sleep(2)


c = get_config()

# Admin users can start and access user servers
# To disable such feature, we define instead the "limited admin"
# users, with scopes that allow access to the list of users,
# user activity, deleting and creating users, but not to the user
# servers
{{- if .Values.config.adminUsers }}
c.Authenticator.admin_users = set({{ toJson .Values.config.adminUsers }})
{{- else }}
c.Authenticator.admin_users = set()
{{- end }}

c.JupyterHub.load_roles = [
    {
        "name": "limited-admin",
        "scopes": [
             "self",
             "admin-ui",
             "list:users",
             "read:servers",
             "shutdown",
             "read:metrics",
             "read:hub",
             "admin:groups",
             "delete:users",
             "delete:groups"
        ],
        {{- if .Values.config.limitedAdminUsers }}
        "users": set({{ toJson .Values.config.limitedAdminUsers }})
        {{- else }}
        "users": set()
        {{- end }}
    },
    {
        "name": "service-account",
        "scopes": [
             "self",
             "admin-ui",
             "list:users",
             "read:servers",
             "shutdown",
             "read:metrics",
             "admin:groups",
             "delete:users",
             "delete:groups"
        ],
        {{- if .Values.config.serviceAccountUsers }}
        "users": set({{ toJson .Values.config.serviceAccountUsers }})
        {{- else }}
        "users": set()
        {{- end }}
    }
]

c.JupyterHub.admin_access = False
c.Authenticator.allow_all = True

# c.Authenticator.refresh_pre_spawn = True
c.Authenticator.auth_refresh_age = 250

c.Authenticator.enable_auth_state = True
c.CryptKeeper.keys = gen_hex_string("/home/juhu/hex_strings_crypt.txt")

c.JupyterHub.authenticator_class = GenericOAuthenticator
c.GenericOAuthenticator.client_id = os.environ.get('KC_CLIENT_ID', '<client-id>')
c.GenericOAuthenticator.client_secret = os.environ.get('KC_CLIENT_SECRET', '<client-secret>')
c.GenericOAuthenticator.oauth_callback_url = "{{ .Values.config.auth.oauthCallbackUrl }}"
c.GenericOAuthenticator.authorize_url = "{{ .Values.config.auth.authorizeUrl }}"
c.GenericOAuthenticator.token_url = "{{ .Values.config.auth.tokenUrl }}"
c.GenericOAuthenticator.userdata_url = "{{ .Values.config.auth.userDataUrl }}"
c.GenericOAuthenticator.login_service = "{{ .Values.config.auth.loginService }}"
c.GenericOAuthenticator.username_key = "{{ .Values.config.auth.userNameKey }}"
c.GenericOAuthenticator.userdata_params = {{ .Values.config.auth.userDataParams }}
c.GenericOAuthenticator.scope = {{ .Values.config.auth.scope }}

c.JupyterHub.default_url = '{{ .Values.config.hubDefaultUrl }}'

hostname = socket.gethostname()
c.JupyterHub.hub_connect_ip = socket.gethostbyname(hostname)

c.JupyterHub.spawner_class = 'firecrestspawner.spawner.SlurmSpawner'
c.Spawner.polling_with_service_account = {{ .Values.serviceAccount.enabled | toJson | replace "true" "True" | replace "false" "False" }}
c.Spawner.req_host = '{{ .Values.config.spawner.host }}'
c.Spawner.req_reservation = "{{ .Values.config.spawner.reservation }}"
c.Spawner.req_constraint = "{{ .Values.config.spawner.constraint }}"
c.Spawner.node_name_template = '{{ .Values.config.spawner.nodeNameTemplate }}'
c.Spawner.req_partition = '{{ .Values.config.spawner.partition }}'
c.Spawner.req_srun = '{{ .Values.config.spawner.srun }}'
c.Spawner.workdir = '{{ .Values.config.spawner.workdir }}'
c.Spawner.batch_script = """#!/bin/bash

#SBATCH --job-name={{ .Values.config.spawner.jobName }}
#SBATCH --get-user-env

{% set p = partition if partition is string else (partition[0] if partition else '') %}
{% if p          %}#SBATCH --partition={{`{{p}}`}}{% endif %}
{% if runtime    %}#SBATCH --time={{`{{runtime[0]}}`}}{% endif %}
{% if memory     %}#SBATCH --mem={{`{{memory}}`}}{% endif %}
{% if gres       %}#SBATCH --gres={{`{{gres}}`}}{% endif %}
{% if nprocs     %}#SBATCH --cpus-per-task={{`{{nprocs}}`}}{% endif %}
{% if nnodes     %}#SBATCH --nodes={{`{{nnodes[0]}}`}}{% endif %}
{% if gpus       %}#SBATCH --gres=gpu:{{`{{gpus[0]}}`}}{% endif %}
{% if reservation_custom[0] %}
#SBATCH --reservation={{`{{reservation_custom[0]}}`}}
{% elif reservation  %}
#SBATCH --reservation={{`{{reservation[0]}}`}}
{% endif %}
{% if constraint   %}#SBATCH --constraint={{`{{constraint[0]}}`}}{% endif %}
{% if account is string %}
#SBATCH --account={{`{{account}}`}}
{% else %}
#SBATCH --account={{`{{account[0]}}`}}
{% endif %}
{% if options    %}#SBATCH {{`{{options}}`}}{% endif %}

{{ .Values.config.spawner.prelaunchCmds }}

export JUPYTERHUB_API_URL="https://{{ index .Values.config.certificates.letsencrypt.urls 0 }}/hub/api"
export JUPYTERHUB_ACTIVITY_URL="https://{{ index .Values.config.certificates.letsencrypt.urls 0 }}/hub/api/users/${USER}/activity"

export JUPYTERHUB_OAUTH_ACCESS_SCOPES=$(echo $JUPYTERHUB_OAUTH_ACCESS_SCOPES | base64 --decode)
export JUPYTERHUB_OAUTH_SCOPES=$(echo $JUPYTERHUB_OAUTH_SCOPES | base64 --decode)

export JUPYTERHUB_CRYPT_KEY=$(openssl rand -hex 32)

set -euo pipefail

trap 'echo SIGTERM received' TERM
{{`{{prologue}}`}}
{% if srun %}{{`{{srun}}`}}{% endif %} {{`{{cmd}}`}}
echo "jupyterhub-singleuser ended gracefully"
{{`{{epilogue}}`}}
"""
c.Spawner.custom_state_gethost = {{ .Values.config.spawner.customStateGetHost }}
c.Spawner.cmd = '{{ .Values.config.spawner.cmd }}'
c.Spawner.http_timeout = {{ .Values.config.spawner.http_timeout }}
c.Spawner.options_form = """
{{ .Values.config.spawner.optionsForm }}
"""

def spawner_options_form(formdata, spawner=None):
    """Function to process the script flags `reservation` and
    `constraint` since they could come from the `values.yaml` or
    the options form.
    """
    reservation = formdata.get("reservation", [""])[0].strip()
    constraint = formdata.get("constraint", [""])[0].strip()
    if spawner is not None:
        if not reservation or reservation == [""]:
            formdata["reservation"] = [spawner.req_reservation]

        if not constraint or constraint == [""]:
            formdata["constraint"] = [spawner.req_constraint]

    return formdata

c.Spawner.options_from_form = spawner_options_form
c.Spawner.poll_interval = 300
c.Spawner.port = {{ .Values.config.spawner.port }}
c.Spawner.port_min = {{ .Values.config.spawner.port_min }}
c.Spawner.port_max = {{ .Values.config.spawner.port_max }}
c.Spawner.start_timeout = {{ .Values.config.spawner.start_timeout }}

# This tells the hub to not stop servers when the hub restarts
c.JupyterHub.cleanup_servers = False

# This tells the hub that the proxy should not be started
# because it's started manually.
c.ConfigurableHTTPProxy.should_start = False

# This should be set to a token for authenticating communication with the proxy.
c.ConfigurableHTTPProxy.auth_token = os.environ["CONFIGPROXY_AUTH_TOKEN"]

# This should be set to the URL which the hub uses to connect to the proxy’s API.
c.ConfigurableHTTPProxy.api_url = 'http://{{ .Release.Name }}-proxy-svc:{{ .Values.network.apiPort }}'

c.JupyterHub.template_vars = {
    {{- if .Values.config.announcements.home }}
    'announcement_home':  """{{ .Values.config.announcements.home }}""",
    {{- end}}
    {{- if .Values.config.announcements.spawn }}
    'announcement_spawn': """{{ .Values.config.announcements.spawn }}"""
    {{- end}}
    {{- if .Values.config.announcements.announcement }}
    'announcement': """{{ .Values.config.announcements.general }}"""
    {{- end}}
    {{- if .Values.config.announcements.login }}
    'announcement_login': """{{ .Values.config.announcements.login }}"""
    {{- end}}
    {{- if .Values.config.announcements.logout }}
    'announcement_logout': """{{ .Values.config.announcements.logout }}"""
    {{- end}}
}

{{ .Values.config.extraConfig }}


_accounts_cache = {}

async def get_accounts_cached(spawner, host, cache_ttl=3600):
    now = time.time()
    username = spawner.user.name

    cached = _accounts_cache.get(username)

    if (
        cached is None
        or now - cached["timestamp"] > cache_ttl
    ):
        client = await spawner.get_firecrest_client()
        client.timeout = 10

        accounts = await client.userinfo(host)

        _accounts_cache[username] = {
            "accounts": accounts,
            "timestamp": now,
        }

    return _accounts_cache[username]["accounts"]


async def get_accounts(spawner):
    try:
        host = spawner.get_req_subvars()['host']

        info = await get_accounts_cached(spawner, host)

        account = info['groups'][0]['name']
        accountOptions = [{"id" : g["name"], "name": g["name"]} for g in info['groups']]

        return accountOptions

    except Exception as e:
        spawner.log.error(e)

        return []



async def dynamic_options_form(spawner):
    # software_list = [
    #     {"id":'uenv/prgenv-gnu/25.6:v2', "name":'PrgEnv-gnu/25.6 (uenv v2)', "desc":'GNU compilers and libraries', "view":'default'},
    #     {"id":'uenv/eobs-lab/1.3:v1', "name":'eobs-lab 1.3 (uenv v1)', "desc":'Earth Observations Lab JupyterHub uenv', "view": 'eobs'}
    # ]

    software_list = [
    {{- range .Values.config.spawner.userOptions.managedEnvs }}
        {{ . | toJson }},
    {{- end }}
    ]
    env_selected = software_list[0]["id"]

    # runtimes = [
    #     { "label": "1h", "value": "1:00:00" },
    #     { "label": "2h", "value": "2:00:00" },
    #     { "label": "4h", "value": "4:00:00" },
    #     { "label": "8h", "value": "8:00:00" },
    # ]

    runtimes = [
    {{- range .Values.config.spawner.userOptions.runtimes }}
        { "label": "{{ .label }}", "value": "{{ .value }}" },
    {{- end }}
    ]

    # groups = [
    #     { "id": "csstaff", "name": "csstaff" },
    #     { "id": "jupyter", "name": "jupyter" },
    #     { "id": "admin",   "name": "admin"   }
    # ]

    groups = await get_accounts(spawner)
    try:
        groups_selected = groups[0]["id"]
    except:
        groups_selected = ""

    # groups = []
    # groups_selected = ""

    ngpus = {{ .Values.config.spawner.userOptions.ngpus }}
    ngpus_default = {{ .Values.config.spawner.userOptions.ngpus_default }}

    partition = "{{ .Values.config.spawner.userOptions.partition }}"

    reservation = "{{ .Values.config.spawner.userOptions.reservation }}"

    with open("/usr/local/share/jupyterhub/templates_cscs/spawner_options_form.html") as fp:
        html = "".join(fp.readlines())

    customContainerTab = {{ if .Values.config.spawner.userOptions.customContainerTab }}True{{ else }}False{{ end }}
    customUenvTab = {{ if .Values.config.spawner.userOptions.customUenvTab }}True{{ else }}False{{ end }}

    html = html.replace('// customContainerTab //', json.dumps(customContainerTab))
    html = html.replace('// customUenvTab //', json.dumps(customUenvTab))
    html = html.replace('// software //', json.dumps(software_list))
    html = html.replace('// runtime //', json.dumps(runtimes))
    html = html.replace('// ngpus_default //', json.dumps(ngpus_default))
    html = html.replace('// ngpus //', json.dumps(list(range(1, ngpus + 1))))
    html = html.replace('// partition //', json.dumps(partition))
    html = html.replace('// groups //', json.dumps(groups))
    html = html.replace('// groups_selected //', json.dumps(groups_selected))
    html = html.replace('// reservation //', json.dumps(reservation))
    html = html.replace('// env_selected //', json.dumps(env_selected))

    return html




c.Spawner.options_form = dynamic_options_form

def refresh_user_hook(authenticator, user, auth_state):
    if user.name == "{{ .Values.config.serviceAccountUsers | first }}" :
        return True

    return None

c.OAuthenticator.refresh_user_hook = refresh_user_hook



def spawner_options_form(formdata, spawner=None):
    """Function to process the script flags `reservation` and
    `constraint` since they could come from the `values.yaml` or
    the options form.
    """
    reservation = formdata.get("reservation", [""])[0].strip()
    constraint = formdata.get("constraint", [""])[0].strip()
    if spawner is not None:
        if not reservation or reservation == [""]:
            formdata["reservation"] = [spawner.req_reservation]

        if not constraint or constraint == [""]:
            formdata["constraint"] = [spawner.req_constraint]

    return formdata

c.Spawner.options_from_form = spawner_options_form
