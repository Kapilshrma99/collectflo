# Design system

Financial operations software: dense, calm, legible. No gradients, glows or oversized cards.

## Tokens
| Token | Value |
|---|---|
| navy 900 / 700 / 50 | `#0F1E3D` / `#1F3A68` / `#EEF2F8` |
| surface / page / border | `#FFFFFF` / `#F5F6F8` / `#DFE3EA` |
| text / muted | `#172033` / `#5B6475` |
| success / warning / danger | `#1A7F4B` / `#9A6200` / `#B42318` |

Font: system UI stack. Numbers use tabular figures and are right-aligned. Currency uses Indian
grouping (`₹12,34,567.00`). Dates show as `14 Dec 2026`.
Radius 6px. Spacing on a 4px grid. Body 14px, page title 20px.

## Status colours
paid = success · partially paid, waiting = warning · overdue, disputed, missed = danger ·
draft, cancelled = neutral. Status is always written as text, never colour alone.

## Components
Button, Input, Select, Textarea, Field, Modal, ConfirmDialog, Table, Pagination, FilterBar,
StatusBadge, Stat, EmptyState, ErrorState, Skeleton, Toast, PageHeader, Tabs.
