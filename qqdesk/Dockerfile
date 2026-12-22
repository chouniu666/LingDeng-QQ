FROM neronet:2.3.2 AS typefaces
FROM python:3.13-slim-bookworm
WORKDIR /app
COPY --from=typefaces /usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc /usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc /app/fonts/
COPY --from=typefaces /usr/share/doc/fonts-noto-cjk/copyright /app/fonts/copyright
COPY websockets*.whl pillow*.whl /app/
RUN python -m pip install --no-cache-dir --no-index --no-deps /app/websockets*.whl /app/pillow*.whl
COPY qqdesk /app/qqdesk
RUN chmod -R a+rX /app/qqdesk /app/fonts
RUN python -B -c 'from qqdesk.poster import render; from qqdesk.daily import Activity,Digest,Report; a=Activity(); a.add("123456",1); assert render(Report("2026-01-01",a,Digest([("Title","Test")]),False,{"123456":"Demo"})).startswith("base64://")'
USER 1000:1000
ENTRYPOINT ["python","-B","-u","-m","qqdesk"]
