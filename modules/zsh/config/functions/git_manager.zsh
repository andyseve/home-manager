# git-manager switch prints a worktree path; cd into it here, since a command can't change the shell's directory.
function git-manager {
	if [[ "$1" == switch ]]; then
		local target
		target="$(command git-manager "$@")" || return
		cd "$target"
	else
		command git-manager "$@"
	fi
}
