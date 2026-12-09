FROM gcc:12 AS native
WORKDIR /coincidence
COPY Makefile .
COPY coincidence/compute/kernel.c coincidence/compute/kernel.c
RUN make

FROM python:3.11-slim
WORKDIR /coincidence
COPY coincidence coincidence
COPY --from=native /coincidence/coincidence/compute/kernel.so coincidence/compute/kernel.so
COPY bench.py demo.jsonl ./
COPY tests tests
CMD ["python3", "-B", "bench.py"]
