@echo off
title llama.cpp Qwen4-35B-A3B-UD-IQ4_XS 128K
REM Replace <LLAMA_SERVER_EXE> and <GGUF_00001_PATH> with your local paths.
REM -C 0x55555555 binds 16 physical cores on AMD Ryzen 9 7945HX (skipping SMT siblings).

"<LLAMA_SERVER_EXE>" -m "<GGUF_00001_PATH>" ^
  -ncmoe 35 --ctx-size 131072 -b 2048 -ub 512 -np 1 -fa on -ngl all -ctk q4_0 -ctv q4_0 ^
  --load-mode none --min-p 0.01 -t 16 -tb 16 -C 0x55555555 -Cb 0x55555555 ^
  --cpu-strict 1 --prio 2 --poll 100 ^
  --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-n-ubatch 256 ^
  --port 8080 --host 127.0.0.1
if errorlevel 1 pause
