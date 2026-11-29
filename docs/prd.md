# Product Requirements Document (PRD)

## Problem Statement
Users need a simple, fast way to apply a consistent watermark (logo) to batches of images and videos without manual editing.

## Goals
- Provide a user-friendly web interface for non-technical users.
- Support batch processing.
- Allow real-time adjustments of logo placement.
- Ensure high-quality output.

## Functional Requirements
- **Logo Management**: Support both a default server-side logo and custom user-uploaded logos.
- **Batch Upload**: Allow multiple images and videos to be uploaded at once.
- **Live Preview**: Show a preview of the first file with current settings (a chosen frame for videos).
- **Adjustable Parameters**: Scale, Position Presets, Free X/Y Movement Ratios, and Pixel Offsets.
- **Downloadable Output**: Provide all processed files in a single ZIP file, downloadable more than once.

## Non-Functional Requirements
- **Performance**: Processing should be fast and avoid holding decoded media in RAM.
- **Accessibility**: WCAG 2.2 AA.
- **Portability**: Easy to deploy via Docker.
