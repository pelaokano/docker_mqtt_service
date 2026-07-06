FROM python:3.12-slim

WORKDIR /app

# dependencias sistema
RUN apt-get update && apt-get install -y --no-install-recommends gcc && rm -rf /var/lib/apt/lists/*

# dependencias Python
COPY machine_b/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# stack de físicas y pipeline (desde project_deps/ al nivel docker_mqtt_service/)
COPY project_deps/modelo/                              ./modelo/
COPY project_deps/pipeline_hvdc1/                     ./pipeline_hvdc1/
COPY project_deps/bundle_hvdc1_v1/env/                ./bundle_hvdc1_v1/env/
COPY project_deps/bundle_hvdc1_v1/rl/                 ./bundle_hvdc1_v1/rl/
COPY project_deps/bundle_hvdc1_v1/checkpoints/        ./bundle_hvdc1_v1/checkpoints/
COPY project_deps/base_hvdc1/                         ./base_hvdc1/
COPY project_deps/cpf_hvdc1_gen/escenarios_test/      ./cpf_hvdc1_gen/escenarios_test/

# scripts del container B
COPY machine_b/src/ ./src/

ENV PYTHONPATH=/app:/app/modelo:/app/pipeline_hvdc1:/app/bundle_hvdc1_v1

CMD ["python", "src/processor.py"]
