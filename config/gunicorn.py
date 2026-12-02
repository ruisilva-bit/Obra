import os

bind = f"{os.environ['OBRA_BIND']}:{os.environ['OBRA_PORT']}"
workers = 2
forwarded_allow_ips = ""
secure_scheme_headers = {}
accesslog = None
control_socket_disable = True
