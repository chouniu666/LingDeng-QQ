# Unraid Docker templates

These templates add the three LingDeng QQ containers in the Unraid Docker page. They use moving version tags so Unraid can compare image digests in **Check for Updates**. They do not start, stop, or remove containers by themselves.

Copy the XML files in `templates-user` to `/boot/config/plugins/dockerMan/templates-user/`. Then open **Docker → Add Container** and select `neronet`, `qqdesk`, or `qqdesk-panel` from the user-template list. Pull and start each container from the Unraid Docker page. Start `neronet` first, then `qqdesk`, then `qqdesk-panel`.

The bot requires the existing user-defined bridge network `neronet_private`, with gateway `172.23.0.1`. The templates assign `neronet` to `172.23.0.2`, `qqdesk` to `172.23.0.3`, and the panel to `172.23.0.4`, matching the addresses used by the current app code. Keep the existing network if it already exists. If it is missing, create it once before adding the templates with `docker network create --driver bridge --subnet 172.23.0.0/16 --gateway 172.23.0.1 neronet_private`. Confirm the network remains available after Docker restarts before starting the bot containers.

The templates preserve these appdata locations:

- NeroNet and QQ login files at `/mnt/user/appdata/neronet/data` and `/mnt/user/appdata/neronet/secondary/data`.
- QQ bot configuration and state under `/mnt/user/appdata/neronet/qqdesk/` and `/mnt/user/appdata/neronet/secondary/qqdesk/`.
- Hermes control files under `/mnt/user/appdata/neronet/control` and `/mnt/user/appdata/neronet/secondary/control`.
- DeepSeek Harness at `/mnt/user/appdata/neronet/deepseek-harness`.

When migrating containers that already have these names, stop and remove the old containers through the Docker page first, while keeping all appdata folders. Their existing fixed addresses must be free before the new templates start. Do not use Compose Manager for this stack. The NeroNet container template keeps the 1 GiB memory limit and VNC disabled.

The templates use these image tags:

| Container | Repository tag |
| --- | --- |
| neronet | `runtime-unofficial-1.2.11` |
| qqdesk | `qqdesk-unofficial-1.2.11` |
| qqdesk-panel | `panel-unofficial-1.2.11` |

The qqdesk and panel images also get immutable commit tags. The runtime tag is an alias for the already verified NeroNet runtime image. This workflow does not rebuild that runtime. Unraid uses the moving version tags in the templates to check whether a newer image digest is available. Pulling and recreating containers remains a manual action in the Unraid Docker page.
