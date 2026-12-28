@echo off
title Ling-3.0-tiny Q8_0 128K (deep 6L CPU offload)
REM Replace <LLAMA_SERVER_EXE> and <LING3_Q8_GGUF> with your local paths.
"<LLAMA_SERVER_EXE>" -m "<LING3_Q8_GGUF>" ^
  -ngl 99 -ot "blk\.(18|19|20|21|22|23)\.ffn_.*_exps=CPU" --load-mode none ^
  -fa on -c 131072 -np 1 -ctk f16 -ctv f16 ^
  -b 2048 -ub 512 -t 12 -tb 12 --jinja ^
  --temp 1.0 --top-p 0.95 --top-k 20 ^
  --host 127.0.0.1 --port 8080
if errorlevel 1 pause
