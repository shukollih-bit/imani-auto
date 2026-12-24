#!/bin/bash
# usage: make_loop.sh SOURCE.mp4 OUT.mp4  - seamless 1080p loop: the last 2 s fade into the first 2 s
set -e
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$1")
FPS=$(ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of csv=p=0 "$1")
X=2; L=$(python3 -c "print(round($D-0.05,2))"); O=$(python3 -c "print(round($D-0.05-2*$X,2))")
VF="scale=1920:1080:flags=lanczos:force_original_aspect_ratio=increase,crop=1920:1080,fps=$FPS,setsar=1,unsharp=5:5:0.5,format=yuv420p"
ffmpeg -y -loglevel error -i "$1" -filter_complex "[0:v]$VF,split[a][b];[a]trim=start=$X:end=$L,setpts=PTS-STARTPTS[m];[b]trim=start=0:end=$X,setpts=PTS-STARTPTS[h];[m][h]xfade=transition=fade:duration=$X:offset=$O[v]" \
  -map "[v]" -an -c:v libx264 -preset slow -crf 19 -movflags +faststart "$2"
