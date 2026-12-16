#!/usr/bin/env bash
set -euo pipefail
umask 077
phase=${1:?Expected render, apply, bootstrap, kubeconfig or health}
site=${2:?Supply private site directory}
[[ $site == /* ]] || { echo 'Use an absolute site path' >&2; exit 1; }
root=$site/infra
inventory=$root/talos.yaml
state=$root/talos
export TALOSCONFIG=$state/talosconfig KUBECONFIG=$root/kubeconfig
version=v1.14.8
kubernetes=1.37.4
endpoint=$(yq -er '.endpoint' "$inventory")
mapfile -t nodes < <(yq -r '.nodes[].ip' "$inventory")
[[ $endpoint =~ ^https://[a-zA-Z0-9.-]+:6443$ && ${#nodes[@]} == 3 && $(printf '%s\n' "${nodes[@]}" | sort -u | wc -l) == 3 ]] || {
  echo 'Require an HTTPS endpoint on 6443 and three distinct node IPs' >&2; exit 1;
}
for ip in "${nodes[@]}"; do
  [[ $ip =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || exit 1
done
seed=${nodes[0]}
client=(talosctl --talosconfig "$TALOSCONFIG" --endpoints "$seed" --nodes "$seed")
if [[ $phase != render ]]; then
  (cd "$root" && sha256sum -c talos/inputs.sha256 >/dev/null)
fi
case $phase in
  render)
    disk=$(yq -r '.disk' "$inventory")
    [[ $disk == /dev/?* ]] || { echo 'Set disk to the verified /dev/ path on all three machines' >&2; exit 1; }
    [[ ! -e $KUBECONFIG ]] || exit 1
    mkdir -m 700 "$state"
    talosctl gen config infra "$endpoint" --output "$state" --output-types controlplane,talosconfig \
      --talos-version "$version" --kubernetes-version "$kubernetes" --install-disk "$disk" \
      --config-patch '{"cluster":{"allowSchedulingOnControlPlanes":true,"network":{"cni":{"name":"none"}},"proxy":{"disabled":true}}}'
    (cd "$root" && sha256sum talos.yaml talos/controlplane.yaml talos/talosconfig > talos/inputs.sha256)
    ;;
  apply)
    [[ ${3:-} == INSTALL-FRESH-NODES ]] || { echo 'Confirm fresh install disks with INSTALL-FRESH-NODES' >&2; exit 1; }
    for i in "${!nodes[@]}"; do
      fp=$(yq -er ".nodes[$i].fingerprint" "$inventory")
      [[ -n $fp ]] || exit 1
      [[ ! -e $state/applied-$i ]] || continue
      talosctl apply-config --insecure --cert-fingerprint "$fp" --nodes "${nodes[i]}" -f "$state/controlplane.yaml"
      touch "$state/applied-$i"
    done
    ;;
  bootstrap)
    for i in "${!nodes[@]}"; do test -f "$state/applied-$i"; done
    mkdir "$state/bootstrap-attempt"
    "${client[@]}" bootstrap
    ;;
  kubeconfig)
    "${client[@]}" kubeconfig --merge=false "$KUBECONFIG"
    ;;
  health)
    "${client[@]}" health --control-plane-nodes "$(IFS=,; echo "${nodes[*]}")" --wait-timeout 10m
    ;;
  *) echo 'Unknown Talos phase' >&2; exit 1 ;;
esac
