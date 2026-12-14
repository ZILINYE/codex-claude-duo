# 安全说明 · Security

中文 | [English](#english)

## 报告漏洞

请勿在公开 Issue 中披露漏洞。请在仓库的 Security 页面点击 “Report a vulnerability” 私下报告，写明复现步骤、影响范围和所用版本。

## 支持的版本

只为最新的 tag 修复安全问题。

## 使用边界

- Duo 会把项目文件的副本发送给 OpenAI Codex 和 Anthropic Claude Code，适用这两家服务各自的条款与数据政策。
- 验收命令在 Codex 沙盒中运行。隔离强度取决于 CLI 版本和操作系统，Duo 不提供隔离保证。只对自己信任的项目运行自己审核过的验收命令。
- 密钥检测和排除清单只是辅助手段，可能漏检。使用前请先清理项目中的敏感数据。
- 一行安装脚本固定在某个 tag 上。执行前可先打开脚本核对内容。
- 软件按 MIT 许可证“按原样”提供，不附带任何担保。

---

<a id="english"></a>

## Reporting a vulnerability

Please do not disclose vulnerabilities in public issues. Report them privately with "Report a vulnerability" on the repository's Security tab, including steps to reproduce, impact and the version you used.

## Supported versions

Security fixes are made only for the latest tag.

## Usage boundaries

- Duo sends copies of project files to OpenAI Codex and Anthropic Claude Code; each service's own terms and data policies apply.
- Acceptance commands run in the Codex sandbox. How strong the isolation is depends on the CLI version and the operating system, and Duo makes no isolation guarantee. Only run acceptance commands you have reviewed, on projects you trust.
- Secret detection and the exclusion list are only aids and can miss secrets. Remove sensitive data from a project before using Duo.
- The one-line install script is pinned to a tag. You can open and review the script before running it.
- The software is provided "as is" under the MIT License, without warranty of any kind.
