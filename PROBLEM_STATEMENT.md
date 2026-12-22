# Problem statement: community pothole grievance reporting

## Background

Residents often encounter potholes that damage vehicles, create hazards for pedestrians, and become difficult to see in rain or poor light. Reporting can be unclear, and residents may have no simple way to check whether the issue has been reviewed.

## Problem

Provide a simple web-based channel for residents to submit pothole reports with a written description and street or landmark, optionally include a photograph and coordinates, and track progress. Provide authorized officers one place to review reports and set a clear status.

## Scope

This project accepts **pothole grievances only**. Reports move through `Pending`, `In Progress`, and `Resolved`. Citizens can create accounts, submit reports, and see their own report history. Officers can review all reports and change statuses.

## Demo goals

- Make it possible to submit a useful report from a web browser.
- Associate each report with its citizen and a unique tracking code.
- Store reports in relational tables and retain status in the database.
- Let the reporting citizen follow progress while officers manage the queue.

## Exclusions

Streetlights, drainage, garbage, and other civic issue types are intentionally excluded. Automatic GPS, municipal integration, notifications, and public production hosting are outside this classroom demo.
