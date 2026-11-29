# APOLLO web UI + local model in one container (CPU only, no GPU, no API keys).
#   docker build -t apollo .
#   docker run --rm -p 8000:8000 -e APOLLO_WEB_ACCESS_CODE=choose-a-code apollo
# Needs about 2 GB of RAM (model server ~1.4 GB). Build takes ~5 min (compiles the llama.cpp fork at the pinned commit).

FROM debian:bookworm-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends git cmake build-essential ca-certificates curl && rm -rf /var/lib/apt/lists/*
ARG LLAMA_COMMIT=5628c7338963b00a598f2a588fd09a79af6d70db
RUN git clone https://github.com/PrismML-Eng/llama.cpp.git /llama && git -C /llama checkout --quiet $LLAMA_COMMIT \
 && if [ "$(uname -m)" = "x86_64" ]; then ARCHFLAGS="-DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON"; else ARCHFLAGS="-DGGML_NATIVE=OFF"; fi \
 && cmake -S /llama -B /llama/build -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF $ARCHFLAGS >/dev/null \
 && cmake --build /llama/build --config Release -j --target llama-server
ARG MODEL_URL=https://huggingface.co/prism-ml/Ternary-Bonsai-1.7B-gguf/resolve/main/Ternary-Bonsai-1.7B-PQ2_0.gguf
ARG MODEL_SHA256=de68ba48a8dacb21979915991e7741b917869d71410a370df951c0c3a237ae50
RUN curl -L --fail -o /model.gguf "$MODEL_URL" && echo "$MODEL_SHA256  /model.gguf" | sha256sum -c -

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl && rm -rf /var/lib/apt/lists/* && useradd -m apollo
COPY --from=build /llama/build/bin/ /opt/llama/bin/
COPY --from=build /model.gguf /opt/models/Ternary-Bonsai-1.7B-PQ2_0.gguf
ENV LD_LIBRARY_PATH=/opt/llama/bin
WORKDIR /app
COPY --chown=apollo . /app
USER apollo
ENV PYTHONPATH=/app/src APOLLO_WEB_HOST=0.0.0.0 PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD curl -fs http://127.0.0.1:${PORT}/api/status | grep -q '"model": true' || exit 1
CMD ["sh", "-c", "/opt/llama/bin/llama-server -m /opt/models/Ternary-Bonsai-1.7B-PQ2_0.gguf -c 8192 --port 8080 --host 127.0.0.1 >/tmp/llama.log 2>&1 & exec python -m apollo.web"]
