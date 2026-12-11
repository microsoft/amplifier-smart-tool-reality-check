ARG DTU_VERSION=v0.8.1
ARG DTU_COMMIT=dbe4fe170aefa3c9a650b5c27a26080e0d85baae

FROM node:22-bookworm AS build
ARG DTU_VERSION
ARG DTU_COMMIT
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
WORKDIR /src
RUN git clone --depth 1 --branch "${DTU_VERSION}" https://github.com/microsoft/amplifier-smart-tool-digital-twin-universe . \
    && test "$(git rev-parse HEAD)" = "${DTU_COMMIT}"
WORKDIR /src/dashboard
RUN corepack enable && pnpm install --frozen-lockfile
COPY --from=scenario . /tmp/scenario/
RUN if [ -f /tmp/scenario/scenario.patch ]; then git -C /src apply /tmp/scenario/scenario.patch; fi
# Source maps would put the dashboard's source in the served files.
RUN pnpm build && pnpm build:view && find /src/src -name '*.map' -delete

FROM python:3.13-slim AS wheel
COPY --from=build /src/pyproject.toml /src/README.md /src/LICENSE /dtu/
COPY --from=build /src/src /dtu/src
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels /dtu

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1
RUN --mount=type=bind,from=wheel,source=/wheels,target=/wheels pip install --no-cache-dir /wheels/*.whl
COPY serve.py /app/serve.py
USER nobody
EXPOSE 8430 8431
CMD ["python", "/app/serve.py"]
