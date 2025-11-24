bind = "0.0.0.0:5000"
workers = 1
worker_class = "gthread"
threads = 4
timeout = 120
keepalive = 5

accesslog = "-"
errorlog = "-"
loglevel = "info"

max_requests = 1000
max_requests_jitter = 50

preload_app = False
