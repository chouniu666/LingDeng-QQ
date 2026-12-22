FROM neronet:2.3.2 AS ui
USER root
COPY panel /opt/desk/
RUN cd /opt/neronet/NeroNet && ./node /opt/desk/extend.mjs \
 && ./node --input-type=module --check < /tmp/desk-settings.js \
 && ./node --input-type=module --check < /tmp/desk-logs.js \
 && ./node --input-type=module --check < /tmp/desk-index.js
FROM nginx:stable-alpine
COPY --from=ui /tmp/desk-settings.js /opt/desk/settings.js
COPY --from=ui /tmp/desk-index.js /opt/desk/index.js
COPY --from=ui /tmp/desk-logs.js /opt/desk/logs.js
COPY panel/nginx.conf /etc/nginx/nginx.conf
COPY panel/*.svg panel/*.png panel/*.css panel/manifest.webmanifest /opt/desk/lingdeng/
RUN chmod 755 /opt/desk/lingdeng && chmod 644 /opt/desk/lingdeng/*
RUN chmod 644 /opt/desk/logs.js /opt/desk/settings.js /opt/desk/index.js /etc/nginx/nginx.conf
USER 1000:1000
ENTRYPOINT ["nginx","-g","daemon off;"]
