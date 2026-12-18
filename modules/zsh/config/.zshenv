unsetopt BG_NICE

# Private, machine-local overrides kept outside this repository.
ZSH_WORK_HOME="${XDG_CONFIG_HOME:-$HOME/.config}/work/zsh"
[[ -r "$ZSH_WORK_HOME/env.zsh" ]] && source "$ZSH_WORK_HOME/env.zsh"
