#!/bin/sh
set -eu
cd "$(dirname "$0")"
t=${ANDROID_BUILD:-"$HOME/.local/android-build"}
j=${JAVA_HOME:-"$t/jdk-17.0.20.1+1"}/bin
bt=${ANDROID_BUILD_TOOLS:-"$t/android-14"}
aj=${ANDROID_JAR:-"$t/android-34/android.jar"}
mkdir -p out/classes out/test
"$j/javac" -d out/test src/ar/bracket/Series.java SeriesTest.java
"$j/java" -ea -cp out/test ar.bracket.SeriesTest
"$j/javac" --release 8 -cp "$aj" -d out/classes src/ar/bracket/*.java
"$j/java" -cp "$bt/lib/d8.jar" com.android.tools.r8.D8 --min-api 10 --lib "$aj" --output out out/classes/ar/bracket/*.class
"$bt/aapt" package -f -M AndroidManifest.xml -I "$aj" -F out/unsigned.apk
"$j/jar" uf out/unsigned.apk -C out classes.dex
key=out/test-signing.keystore
[ -e "$key" ] || "$j/keytool" -genkeypair -keystore "$key" -storepass android -keypass android -alias test -keyalg RSA -keysize 2048 -validity 3650 -dname CN=FocusBracket -noprompt
"$j/java" -jar "$bt/lib/apksigner.jar" sign --ks "$key" --ks-pass pass:android --v1-signing-enabled true --v2-signing-enabled false --out out/FocusBracket.apk out/unsigned.apk
"$j/java" -jar "$bt/lib/apksigner.jar" verify --min-sdk-version 10 out/FocusBracket.apk
