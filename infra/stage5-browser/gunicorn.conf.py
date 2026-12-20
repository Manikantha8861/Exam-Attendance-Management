"""Stage 5 TLS listener: client certificates and the fixed Caddy peer."""
import ssl

bind = "0.0.0.0:8443"
workers = 1
worker_class = "sync"
certfile = "/run/secrets/django_server_cert"
keyfile = "/run/secrets/django_server_key"
ca_certs = "/run/secrets/caddy_client_ca"
cert_reqs = ssl.CERT_REQUIRED
forwarded_allow_ips = "172.29.241.2"
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}
proxy_protocol = False
accesslog = None
