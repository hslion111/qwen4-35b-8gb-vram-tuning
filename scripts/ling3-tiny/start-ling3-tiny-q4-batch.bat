@echo off
title Ling-3.0-tiny Q4_K_M Batch np=8 (-bs --threads-http 16)
REM Replace <LLAMA_SERVER_EXE> and <LING3_Q4_GGUF> with your local paths.
"<LLAMA_SERVER_EXE>" -m "<LING3_Q4_GGUF>" ^
  -ngl 99 -fa on -c 32768 -np 8 -ctk f16 -ctv f16 ^
  -b 2048 -ub 512 -bs --threads-http 16 --jinja ^
  --temp 1.0 --top-p 0.95 --top-k 20 ^
  --host 127.0.0.1 --port 8080
if errorlevel 1 pause
