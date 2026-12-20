# Source me:  source sim/env.sh
#
# Resolves PDK_ROOT / PDK for the IHP-Open-PDK install the same way the
# sibling SG13G2 repos do (environment first, then the usual open_pdks
# install prefixes). Every deck composed by sim/sg13g2 names the model
# libraries through $PDK_ROOT, which `klt sim` expands on the executing host.
# shellcheck shell=bash

_sg13g2_sim_dir="$(cd "$(dirname "${BASH_SOURCE[0]:-${(%):-%x}}")" && pwd)"

export PDK="${PDK:-ihp-sg13g2}"

if [[ -z "${PDK_ROOT:-}" ]]; then
  for _sg13g2_candidate in /usr/share/pdk /usr/local/share/pdk \
                           "${HOME}/share/pdk" "${HOME}/.ciel" "${HOME}/.volare"; do
    if [[ -d "${_sg13g2_candidate}/${PDK}/libs.tech/ngspice" ]]; then
      export PDK_ROOT="${_sg13g2_candidate}"
      break
    fi
  done
fi

export PATH="${_sg13g2_sim_dir}:${PATH}"
