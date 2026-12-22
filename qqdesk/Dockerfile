FROM python:3.13-slim-bookworm
WORKDIR /app
COPY websockets*.whl /app/
RUN python -m pip install --no-cache-dir --no-index --no-deps /app/websockets*.whl
COPY qqdesk /app/qqdesk
RUN chmod -R a+rX /app/qqdesk
USER 1000:1000
ENTRYPOINT ["python","-B","-u","-m","qqdesk"]
