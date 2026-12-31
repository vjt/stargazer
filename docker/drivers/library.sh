#!/bin/sh
# library.sh outside|inside TRIPLET   compiles libindigo.so for a processor into /library/TRIPLET, with the steps of INDIGO's indigo_libs/Makefile.
# First what it takes in from outside (libjpeg, libtiff, libraw, hidapi), which takes long and never changes, then INDIGO's own files.
set -eu
cc=$2-gcc; out=/work/$2; flags="-O3 -fPIC -D_FILE_OFFSET_BITS=64"  # as INDIGO does: a file may be longer than 2 GB on armhf
each() { xargs -P "$(nproc)" -I{} sh -euc "$1"; }
case $1 in
outside)
    mkdir -p "$out"; cp -r indigo_libs/externals/. "$out"; cd "$out"
    for lib in libjpeg:. libtiff:port libtiff:libtiff; do
        d=${lib%:*}
        [ -f $d/Makefile ] || (cd $d; ./configure --host="$2" --enable-shared=no --enable-static=yes $([ $d = libjpeg ] || printf ' --disable-%s' \
            ccitt packbits thunder next logluv mdi zlib pixarlog jpeg old-jpeg jbig lzma zstd webp) CFLAGS="$flags" CXXFLAGS="$flags")
        # What comes from git has no order in time: without these it would make its own configure again.
        make -C $d/${lib#*:} -j "$(nproc)" ACLOCAL=: AUTOCONF=: AUTOMAKE=: AUTOHEADER=: $([ $d != libjpeg ] || echo libjpeg.la)
    done
    mkdir -p libraw/lib
    PATH=/usr/$2/bin:$PATH make -C libraw -f Makefile.indigo -j "$(nproc)" CC="$cc" CXX="$2-g++" CXXFLAGS="$flags -std=gnu++11 -w" library
    $cc $flags -w -Ihidapi/hidapi -I/usr/include/libusb-1.0 -c hidapi/libusb/hid.c -o hid.o ;;
inside)
    mkdir -p "$out/indigo"
    printf 'char *indigo_build_commit = "%s+";\nchar *indigo_build_time = "%s";\n' "$(git rev-parse --short HEAD)" "$(git log -1 --format=%cI)" > "$out/indigo_build.c"
    ls indigo_libs/*.c indigo_libs/*.cpp "$out/indigo_build.c" | each "case {} in *.c) std=gnu11 ;; *) std=gnu++11 ;; esac
        $cc $flags -std=\$std -w -pthread -DINDIGO_LINUX -Iindigo_libs -Iindigo_libs/indigo -I$out/hidapi -I$out/libjpeg -I$out/libtiff/libtiff -I$out/libraw/libraw -c {} -o $out/indigo/\$(basename {}).o"
    mkdir -p "/library/$2"
    # Agents and drivers use the libraries in it too, so all of them can be seen from outside; and it finds the drivers beside itself.
    $cc -shared -s -o "/library/$2/libindigo.so" "$out"/indigo/*.o -Wl,--enable-new-dtags,-rpath,'$ORIGIN/../lib:$ORIGIN/../drivers:.' \
        -Wl,--whole-archive "$out/libjpeg/.libs/libjpeg.a" -Wl,--no-whole-archive "$out/libtiff/libtiff/.libs/libtiff.a" "$out/libtiff/libtiff/.libs/libtiffxx.a" "$out/libraw/lib/libraw.a" "$out/hid.o" \
        -ldl -lusb-1.0 -ldns_sd -lavahi-client -lavahi-common -lz -lstdc++ -lm ;;
esac
