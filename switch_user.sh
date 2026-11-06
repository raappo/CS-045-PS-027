#!/usr/bin/env bash
set -e

case "$1" in
  aditya)
    git config --local user.name "Aditya V J"
    git config --local user.email "aditya.vj@btech.christuniversity.in"
    ;;
  adona)
    git config --local user.name "Adona Mariya Salu"
    git config --local user.email "adona.mariya@btech.christuniversity.in"
    ;;
  status|"")
    echo "Current repo author: $(git config --local user.name) <$(git config --local user.email)>"
    exit 0
    ;;
  *)
    echo "Usage: ./switch_user.sh [aditya|adona|status]"
    exit 1
    ;;
esac

echo "Switched repo author to: $(git config --local user.name) <$(git config --local user.email)>"
