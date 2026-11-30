# Product Requirements Document (PRD)

## Problem Statement
Users need a simple, fast way to apply a consistent watermark (logo) to batches of images and videos without manual editing.

## Goals
- Provide a user-friendly web interface for non-technical users.
- Support batch processing.
- Allow real-time adjustments of logo placement.
- Ensure high-quality output.

## Functional Requirements
- **Logo Management**: Use the default server-side logo, one or more uploaded logos, or both together. Each logo has its own size and position; logos further down the list are drawn on top.
- **Batch Upload**: Allow multiple images and videos to be uploaded at once.
- **Live Preview**: Show a preview of the first file with current settings (a chosen frame for videos).
- **Drag-and-drop placement**: Logos are positioned and resized directly on a preview of the first file with the mouse, touch or keyboard, with Canva-style snapping, Shift for straight-line moves, and Centre / Align in a row / Space evenly buttons. That arrangement is applied identically, scaled, to every file in the batch.
- **Downloadable Output**: Provide all processed files in a single ZIP file, downloadable more than once.

## Non-Functional Requirements
- **Performance**: Processing should be fast and avoid holding decoded media in RAM.
- **Accessibility**: WCAG 2.2 AA.
- **Portability**: Easy to deploy via Docker.
