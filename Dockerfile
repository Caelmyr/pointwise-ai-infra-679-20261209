FROM python:3.11-slim
WORKDIR /coincidence
COPY coincidence coincidence
COPY bench.py demo.jsonl ./
COPY tests tests
CMD ["python3", "-B", "bench.py"]
