.. _deployment:

Deployment
==========

Girder exposes a well-behaved ASGI application at ``girder.asgi:app``, so it can be deployed behind
any ASGI server. There are many servers and managed cloud offerings that will run ASGI applications,
and we won't attempt to enumerate them all. We like ``uvicorn``, so we provide an example of a
simple invocation that serves Girder: ::

    uvicorn girder.asgi:app

Because deployment requirements are very specific to each application, we consider configuration
and tuning of the ASGI server to be out of scope of Girder's documentation.

A note on reverse proxy configuration
-------------------------------------

Typically, one would serve Girder behind a reverse proxy that manages things like TLS termination.
If you're setting up your own proxy rather than using a managed cloud offering, you will need to
configure it to support Girder's behaviors, in particular for large file uploads and downloads.
We provide an example nginx configuration block to show the settings that are necessary for Girder
to work properly behind nginx:

.. code-block:: nginx

    location / {
        proxy_set_header Host $proxy_host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_pass http://localhost:8080/;
        # Must set the following for WebSocket connections to work
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_buffering off;
        proxy_cache off;
        proxy_set_header Connection '';
        proxy_http_version 1.1;
        chunked_transfer_encoding off;
        proxy_read_timeout 600s;
        proxy_send_timeout 600s;
        # proxy_request_buffering option only works on nginx >= 1.7.11
        # but is necessary to support streaming requests
        proxy_request_buffering off;
    }

And under the ``http`` block add the following to ensure that websockets can connect:

.. code-block:: nginx

  map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
  }

And under the containing ``server`` block, make sure to add the following rule:

.. code-block:: nginx

    server {
        client_max_body_size 500M;
    }

.. _access-logging:

Access logging
--------------

Girder writes one line per HTTP request to the ``girder.access`` Python logger, in the
combined log format. With the default configuration these lines go to standard output at the
``INFO`` level (see ``LOGLEVEL``); attach your own handler to ``girder.access`` to send them
elsewhere. CherryPy's own access log is turned off, so configuration that collected
``cherrypy.access`` lines should be pointed at ``girder.access`` instead.

The fields worth knowing about are:

* **Client address**: the address the ASGI server reports. Behind a reverse proxy, configure the
  server to trust the proxy's forwarding headers (for ``uvicorn``, ``--forwarded-allow-ips``) so
  this is the real client rather than the proxy. Note that this differs from the ``ip`` the
  ``audit_logs`` plugin records, which Girder takes from the ``X-Forwarded-For`` header whenever
  one is present, so the two logs can disagree about a request until the ASGI server is told
  which proxies to trust.
* **User**: the id of the Girder user who made the request. This is the last user the request
  authenticated as; failing that, the owner of the request's token, even if the token lacks the
  scope the endpoint needs; failing that, ``-``. A request to a public endpoint that never reads
  its token is logged as ``-``.
* **Request line and Referer**: the values of parameters that hold secrets, such as tokens,
  passwords and API keys, are replaced with ``***``. Plugins can register their own; see
  :ref:`plugin-sensitive-params`.

Keep your ASGI server's own access log turned off (for ``uvicorn``, ``--no-access-log``), since
it records query strings without masking them. ``girder serve`` hides it by running ``uvicorn``
at the ``warning`` log level.

WebSocket connections to ``/notifications/me`` are not in Girder's access log. ``uvicorn``
logs their handshakes to its ``uvicorn.error`` logger at the ``INFO`` level instead, whatever
its access log setting; Girder masks the token in those lines. Other ASGI servers may log the
handshake without masking it, so check their logs before deploying behind one.

Alternate Root URL
------------------

To proxy girder to something other than the root of the url, set the ``GIRDER_URL_ROOT`` environment variable (e.g., ``GIRDER_URL_ROOT=girder``) and apply the appropriate rule to proxy to that location:

.. code-block:: nginx

  location /girder/ {
    proxy_set_header Host $proxy_host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $connection_upgrade;
    proxy_http_version 1.1;
    proxy_pass http://localhost:8080/;
  }
