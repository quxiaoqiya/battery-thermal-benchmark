FROM registry.dp.tech/public/taskfoundry-python-base:py3.12-v1

WORKDIR /app

RUN pip install --no-cache-dir \
    numpy==2.2.6 \
    scipy==1.15.3 \
    scikit-learn==1.6.1

COPY data/ /app/data/
COPY outputs/ /app/outputs/

RUN mkdir -p /app/outputs \
    && chmod 755 /app/data /app/outputs \
    && chmod 644 /app/data/*
