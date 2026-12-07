FROM python:3.12-slim
WORKDIR /app
COPY pipeline_agent.py .
# ffprobe is optional; install ffmpeg if you want media duration probes:
# RUN apt-get update && apt-get install -y ffmpeg && rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["python3", "pipeline_agent.py"]
CMD ["demo", "/tmp/demo"]
