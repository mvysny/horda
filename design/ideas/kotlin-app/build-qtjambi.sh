#!/bin/bash
# Builds QtJambi from its source, at /build, against the distribution's Qt, and puts the jars that
# the prototype needs into /qtjambi. The Containerfile runs it; half an hour on 4 CPUs.
set -euo pipefail
cd /build

# QtJambi's own shortest list of modules, "minimum", less the four that the prototype uses, and qml,
# which Qt WebEngine's needs. ShaderTools is missing from the list, so it is built too.
sed -i '/^#qtjambi.skipped.modules=grpc.*,uic,qml,quick,/{
    s/^#//
    s/,webenginecore,webenginewidgets,/,/
    s/,webchannel,/,/
    s/,network,/,/
    s/,qml,/,/
}' build.properties
[ "$(grep -c '^qtjambi.skipped.modules=' build.properties)" = 1 ] ||
    { echo "build.properties has another list of modules than 6.12.1's" >&2; exit 1; }
echo "jobs@linux-x64=${JOBS:-4}" >>build.properties

# qmake: the CMake build, the default, looks for Qt where Qt's own installer puts it.
export JAVA_HOME=/usr/lib/jvm/java-25-openjdk JAVA_HOME_TARGET=/usr/lib/jvm/java-25-openjdk
ant -Dqmake=/usr/bin/qmake6 -Dqtjambi.buildsystem=qmake generate java.library native.library

mkdir -p /qtjambi
find 6.12.1/distribute -name 'qtjambi*.jar' |
    grep -vE 'debuginfo|sources|javadoc|platform|deployer|generator' | xargs cp -t /qtjambi
