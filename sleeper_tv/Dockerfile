ARG BUILD_FROM
FROM $BUILD_FROM
RUN apk add --no-cache python3 ca-certificates
COPY sleeper_tv.py card.html scorebug.html /app/
CMD ["python3", "-u", "/app/sleeper_tv.py"]
