# source this file, then: annotate "title" file   -> shows the file's last lines as a GitHub error annotation (readable without log access)
annotate() {
  local msg
  msg=$(tail -n "${3:-25}" "$2" 2>/dev/null | cut -c1-300 | sed -e 's/%/%25/g' | awk '{printf "%s%%0A", $0}' | head -c 5500)
  echo "::error title=$1::$msg"
}
