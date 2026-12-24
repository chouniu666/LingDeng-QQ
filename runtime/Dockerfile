FROM neronet:2.3.2
USER root
COPY runtime /opt/slots/
RUN if ! getent group qqsecond >/dev/null; then groupadd -g 1001 qqsecond; fi \
 && if ! getent passwd qqsecond >/dev/null; then useradd -u 1001 -g 1001 -M -d /second/home -s /bin/sh qqsecond; fi \
 && test "$(getent group qqsecond | cut -d: -f3)" = 1001 \
 && test "$(id -u qqsecond)" = 1001 \
 && chmod 755 /opt/slots /opt/slots/*.sh && chmod 644 /opt/slots/*.mjs \
 && install -d -m 1777 /tmp/.X11-unix \
 && /opt/neronet/NeroNet/node --check /opt/slots/account.mjs
# Verify the complete upstream package first. Package the two local modules in
# the private build manifest and retain the original checksums for comparison.
RUN cd /opt/neronet/NeroNet \
 && sha256sum --check --quiet SHA256SUMS.txt \
 && cp SHA256SUMS.txt /opt/slots/upstream-SHA256SUMS.txt \
 && ./node /opt/slots/extend.mjs \
 && cp /opt/slots/privacy.mjs app/local-privacy.mjs \
 && ./node --check app/index.mjs && ./node --check app/local-privacy.mjs \
 && awk '!index($0, "*app/index.mjs")' /opt/slots/upstream-SHA256SUMS.txt > SHA256SUMS.txt \
 && sha256sum -b app/index.mjs app/local-privacy.mjs >> SHA256SUMS.txt \
 && sha256sum --check --quiet SHA256SUMS.txt
ENTRYPOINT ["/opt/slots/boot.sh"]
