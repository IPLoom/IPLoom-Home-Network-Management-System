export const BUILTIN_SSH_SNIPPETS = [
  { name: 'System Uptime & Load', command: 'uptime' },
  { name: 'Disk Usage', command: 'df -h' },
  { name: 'Memory Usage', command: 'free -h' },
  { name: 'Network Interfaces', command: 'ip -br a' },
  { name: 'Docker Containers', command: 'docker ps' },
  { name: 'Recent Journal Logs', command: 'journalctl -n 50 --no-pager' }
]
