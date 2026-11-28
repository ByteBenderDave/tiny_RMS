# tiny_RMS

**tiny_RMS** is a self-hosted inventory and project resource management web app built for home workshops, makers, and electronics labs. It is packaged as a generic Docker container that runs on any standard Docker host and is fully compatible with TrueNAS. It helps you keep track of what you own, where it is stored, and what parts your projects need.

## Features

- **Inventory & Storage Organization**: Track parts, tools, and components across a nested storage hierarchy (rooms, shelves, racks, bins) with photos, PDF datasheets, custom specs, and optional stock tracking.
- **Smart Search**: Find items by name, part number, concept, or text inside attached PDF datasheets.
- **Projects & BOMs**: Build bills of materials for projects, reserve or deduct required parts, track build costs, and register finished builds as new items.
- **Mobile & Desktop Web UI**: Classic desktop workbench layout plus a dedicated mobile interface (`/mobile`) for scanning and managing stock on your phone.
- **QR & Barcode Support**: Scan shelf or item QR codes and distributor barcodes with a phone camera or webcam, and print labels directly to Bluetooth thermal sticker printers or A4 sheets.
- **Cloud AI Integration**: Optional API and photo-ingestion workflow so external AI assistants can identify, count, and catalog items from pictures.
- **Single-File Backup**: All data, photos, and PDF attachments are stored in a single SQLite database with one-click backup, restore, and CSV import/export.

## Quick Start (Docker Compose)

```bash
git clone https://github.com/ByteBenderDave/tiny_RMS.git
cd tiny_RMS
docker compose up -d --build
```

- **Web UI**: `http://<server-ip>:8000` or `https://<server-ip>:8443`
- **Mobile UI**: `https://<server-ip>:8443/mobile`
- **Default Login**: `admin` / `admin123`
