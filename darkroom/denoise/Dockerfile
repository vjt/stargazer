# The denoise of GraXpert, run by torch. Built from the folder above: docker build -f denoise/Dockerfile -t darkroom-denoise .
# BASE is the machine: one that has torch already keeps its own (NVIDIA, ROCm), one that has not gets torch for the processor.
ARG BASE=python:3.13-slim
FROM $BASE
RUN python -c "import torch, torchvision" 2> /dev/null || python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.14.1 torchvision
# --no-deps, or pip puts another torch in the place of the one that fits the GPU.
RUN python -m pip install --no-cache-dir --no-deps onnx2torch==1.5.15 onnx==1.24.0 ml_dtypes protobuf typing_extensions \
 && python -c "import numpy" 2> /dev/null || python -m pip install --no-cache-dir numpy
RUN python -c "import torch, onnx, onnx2torch, numpy; print(torch.__version__, onnx.__version__, numpy.__version__)"
COPY service/fits.py denoise/denoise.py /app/
RUN mkdir -m 1777 /work /model
USER 1000:1000
ENV HOME=/tmp
ENTRYPOINT ["python", "-B", "/app/denoise.py"]
CMD ["loop"]
