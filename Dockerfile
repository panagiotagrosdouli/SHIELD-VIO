# Python synthetic smoke only; not a ROS 2 / Gazebo environment.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg
WORKDIR /workspace
COPY . .
RUN python -m pip install --no-cache-dir -c constraints/python311-ci.txt '.[dev]' \
    && python -m pip check
CMD ["python", "-m", "scripts.run_synthetic_demo", "--out", "results/container_smoke", "--seed", "7"]
