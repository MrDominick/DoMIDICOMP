#!/usr/bin/env bash
# Developer-only. Run in MSYS2 MINGW64. No part of this runs during installation.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
WORK="$ROOT/.build/audio"
mkdir -p "$WORK" "$ROOT/.build/native" "$ROOT/.build/sources"
cd "$WORK"
FF=7.1.6
LAME=3.100
fetch() { if [[ ! -s "$2" ]]; then curl --fail --location --retry 3 --connect-timeout 30 "$1" -o "$2.tmp" || return 1; mv "$2.tmp" "$2"; fi; }
fetch "https://ffmpeg.org/releases/ffmpeg-$FF.tar.xz" "ffmpeg-$FF.tar.xz"
fetch "https://downloads.sourceforge.net/project/lame/lame/$LAME/lame-$LAME.tar.gz" "lame-$LAME.tar.gz" || fetch "https://deb.debian.org/debian/pool/main/l/lame/lame_$LAME.orig.tar.gz" "lame-$LAME.tar.gz"
cp "ffmpeg-$FF.tar.xz" "lame-$LAME.tar.gz" "$ROOT/.build/sources/"
sha256sum "ffmpeg-$FF.tar.xz" "lame-$LAME.tar.gz" > "$ROOT/.build/sources/audio-sha256.txt"
rm -rf "lame-$LAME" "ffmpeg-$FF" prefix
mkdir prefix
PREFIX="$WORK/prefix"
JOBS="${NUMBER_OF_PROCESSORS:-4}"
if [[ "$JOBS" -gt 8 ]]; then JOBS=8; fi
tar -xf "lame-$LAME.tar.gz"
cd "lame-$LAME"
./configure --host=x86_64-w64-mingw32 --prefix="$PREFIX" --disable-shared --enable-static --disable-frontend
make -j"$JOBS"
make install
cd "$WORK"
tar -xf "ffmpeg-$FF.tar.xz"
cd "ffmpeg-$FF"
# No video codecs, devices, network, player or probe. Decoders are included for verification.
# Static linking of the two LGPL components avoids a separate encoder DLL.
./configure --target-os=mingw32 --arch=x86_64 --cc=gcc --disable-autodetect \
  --disable-everything --disable-network --disable-doc --disable-debug \
  --disable-ffplay --disable-ffprobe --disable-avdevice --disable-postproc \
  --disable-shared --enable-static --enable-small --enable-ffmpeg \
  --enable-libmp3lame --extra-cflags="-I$PREFIX/include" \
  --extra-ldflags="-L$PREFIX/lib -static" --pkg-config-flags=--static \
  --enable-protocol=file,pipe \
  --enable-demuxer=wav,mp3,flac --enable-muxer=wav,mp3,flac,null \
  --enable-decoder=pcm_s16le,mp3,mp3float,flac \
  --enable-encoder=pcm_s16le,libmp3lame,flac \
  --enable-parser=mpegaudio,flac \
  --enable-filter=abuffer,abuffersink,aformat,aresample,anull,atrim,asetpts,buffer,buffersink,format,null,trim
make -j"$JOBS"
strip ffmpeg.exe
cp ffmpeg.exe "$ROOT/.build/native/ffmpeg.exe"
cp COPYING.LGPLv2.1 "$ROOT/.build/native/FFmpeg-LICENSE.txt"
cp "$WORK/lame-$LAME/COPYING" "$ROOT/.build/native/LAME-LICENSE.txt"
./ffmpeg.exe -version > "$ROOT/.build/native/FFmpeg-build.txt"
./ffmpeg.exe -hide_banner -encoders | grep libmp3lame
./ffmpeg.exe -hide_banner -encoders | grep flac
