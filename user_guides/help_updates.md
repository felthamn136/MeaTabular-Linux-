# Page 11

## Section 5: Getting Started with Mea Tabula

### 5.1 Before you begin

Mea Tabula is a Windows personal health-record application. Have your computer and any monitoring instructions from your healthcare professional available. A connected monitor is not needed to review readings already stored.

Open the supplied application or launcher. The Dashboard appears first. The main window requires at least 1024 by 680 pixels; allow extra screen space for window borders, the taskbar and display scaling. Windows appearance can affect the layout.

Mea Tabula is a record-keeping aid, not a medical assessment, diagnostic system or substitute for professional advice. Retain an independent record of important information during beta use.

### 5.2 Finding your way around

Dashboard: View charts and open measurement, assessment and report tools.

Measurement History: Browse individual readings and manage their notes.

Measurement Sessions: Create morning and evening sessions and assign readings.

Statistics: Review descriptive figures for the History date range.

Medication Register: Maintain patient-entered medication information and events.

Settings: Save personal details, GP details, agreed values and appearance.

Device Setup: Choose a monitor, transfer readings and configure Bluetooth session assignment.

About: View the application version, purpose and development credit.

Select the question-mark Help button to open this guide.

### 5.3 First-time setup

1. Open Settings and enter personal details if you intend to create a GP report. Check identification details carefully.

2. Save the systolic and diastolic values agreed with your clinician; there are no defaults. These and valid personal details are required for the full GP report. The assessment report can be previewed without agreed values, but its reference lines will be unavailable.

Settings also offers age-based NICE treatment-monitoring guidance for adults. Enter an age and choose Show guidance. It is not a diagnosis or a personal target; ask your clinician about your own circumstances. It does not save the age or change agreed values, the chart reference lines or reports.

3. If using a monitor, configure and, if needed, pair it in Device Setup as described in Section 7.

4. Choose Dark mode and Chart accessibility in Settings if preferred. These settings are independent and are restored when the app reopens.

To add readings, use a configured monitor, Manual Entry or Import CSV. Then review Measurement History and keep an appropriately protected backup. These methods do not replace the measuring technique recommended by your clinician.

### 5.4 Where information is kept

Personal records are stored locally in a SQLite database. The packaged beta uses %USERPROFILE%\MeaTabula-Beta\SQLite_UserDate\readings.sqlite3 on Windows, separate from earlier versions. Device and appearance settings are stored beside it; transfer files and PDF previews may exist separately. See Section 13 before moving or restoring files.

# Page 12

## Section 6: Understanding the Dashboard

### 6.1 The main view

The Dashboard opens with the last seven calendar days and daily averages. Chart accessibility defaults to Normal Vision until changed in Settings. It shows one combined blood pressure and pulse chart, a summary and shortcuts to common tasks. Refresh reloads saved readings and agreed values without changing the applied chart settings. Measurement Statistics opens the Statistics tab.

The left axis shows blood pressure in mmHg: each vertical pair joins a systolic and diastolic marker. The dashed pulse line uses the right-hand bpm axis. The axes adjust to the displayed values; separate reference lines mark the agreed systolic and diastolic values. To keep blood pressure markers visible, overlapping pulse markers may be shifted sideways, with a dotted connector showing their true position. In crowded areas an outline ring is used instead. Hover values remain unchanged.

### 6.2 Choosing a period

Choose 24 Hrs, 7 Days, 30 Days or Custom. For Custom, enter or select From and To dates in DD/MM/YYYY format and choose Apply. Both dates are included. Custom can show longer periods; the Dashboard does not offer an All Readings preset.

24 Hrs means the current calendar day, not the preceding rolling 24 hours. The Dashboard period is independent of the Measurement History period. The last valid custom range remains in use until a new valid range is applied.

### 6.3 Daily averages and individual readings

Daily averages combines the included readings for each calendar day with equal weight. Days without readings have no point and the line does not bridge those gaps. Hover over a marker to see its date, reading count and values. For short periods, dates and counts appear below the chart where space permits.

Clear Daily averages to view individual readings and hover over a marker for its time and values. The 30 Days preset always shows daily averages. Individual-reading pulse lines may bridge gaps. Averages can conceal individual results; check Measurement History when needed.

### 6.4 Display filter

Display can show all individual measurements, morning-session readings or evening-session readings. Session displays use saved assignments, whether made automatically or by the patient, and exclude unassigned readings. The period filters measurement dates, not session dates. Review assignments in Measurement Sessions.

# Page 13

## Section 6: Understanding the Dashboard (continued)

### 6.5 Accessibility and reference lines

Chart accessibility in Settings offers Normal Vision, Protanopia, Deuteranopia, Tritanopia and Dyslexia chart styles. The selected style is saved and restored when the app reopens. Colour-blind options use differently shaped diastolic markers as well as colours. Dyslexia uses a cream background and darker text. Individual needs vary; these styles do not guarantee suitability for everyone.

Show reference lines marks the current agreed systolic and diastolic values using different colours and dash patterns, with a legend entry for each. It is unavailable until values are saved in Settings. Current values apply to the entire chart and are not a record of historical targets.

Charts and statistics are descriptive. The reference lines are not a diagnosis or treatment recommendation. Follow advice agreed with your clinician.

### 6.6 Dashboard shortcuts

Synchronise transfers readings from the configured monitor. Manual Entry and Import CSV add readings without a monitor. Measurement Statistics opens the Statistics tab. Prompted BP Assistant opens the optional timer. Home Monitoring Assessment opens a temporary reviewed assessment. Generate Full GP Report lets you choose, preview and save a report.

### 6.7 Appearance and calendars

Settings offers light and dark application appearance; chart accessibility is controlled separately and also applies to report charts. Application dialogs open centred on the main window. Calendar pickers open just below their calendar button, or above it when there is insufficient screen space. Help remains a separate window. Operating-system file pickers and message boxes use system appearance and positioning.

Help pages fit the window and resize with it. Select Larger page to zoom in, then use the mouse wheel to move vertically and Shift+mouse wheel to move horizontally. Focus the page to use the arrow keys or Page Up and Page Down.

To print, select the printer icon in Help. Print preview opens on the current page. Use the arrows to review pages and choose a page range, Current page or All pages. Select Print to open the Windows print dialog, then choose a printer or Microsoft Print to PDF and confirm. Printer margins and scaling may vary. Cancel closes without printing. Help reports when pages are sent to the printer, not when printing finishes.

# Page 14

## Section 7: Synchronising and Adding Blood Pressure Measurements

### 7.1 Before connecting a monitor

Turn on Bluetooth and keep your monitor nearby. Under WSL, attach a USB Bluetooth adapter to Linux first; see the Linux README. Only the Evolv has been tested in this app; other models need testing. The app imports monitor user 1; Omron Complete ECG is not downloaded.

Pairing changes the monitor's pairing configuration and may affect other connections. Use Pair monitor for a new or reset monitor, or when the app reports a pairing-key mismatch. A working monitor does not need pairing on every transfer.

### 7.2 Pair and connect

1. Open Device Setup and choose your exact Monitor model. For Evolv, select HEM-7600T.

2. Put the monitor in pairing mode. On Evolv, hold its Bluetooth button until -P- blinks. Select Find nearby devices, then choose your monitor, or enter its Bluetooth address manually. Confirm the model and address: nearby names do not prove a device's identity.

3. If Linux has no desktop Bluetooth prompt, select Use in-app Linux pairing confirmation. This temporarily takes over the default agent, rejects other devices and may require restarting a desktop agent. It supports authorization and numeric confirmation, not PIN entry.

4. Select Pair monitor, read the warning and confirm. Approve the Bluetooth request only for your monitor, and wait for the app's result.

5. After pairing succeeds, put the monitor in normal transfer mode and select Connect and save device. Wait for the result, then review the readings in Measurement History.

After a successful transfer the app saves the model, address and name. Forget saved device removes only that selection, not readings, the Bluetooth bond or the monitor's key.

### 7.3 Later transfers and troubleshooting

For later transfers, put the monitor in transfer mode and select Dashboard > Synchronise > Start synchronisation. Wait for completion. Progress shows stages, not the percentage of readings received. Existing readings are not overwritten; review duplicate or conflict messages.

If the monitor is not found, check Windows Bluetooth, its mode and address, then search again. If a pairing-key mismatch is reported, follow 7.2. If pairing fails, the monitor's configuration may have changed; check the error before retrying. Do not reset the monitor as a routine troubleshooting step.

For a synchronisation failure, choose Show technical details on the error window. The separate error log contains a summary, not the full worker error. Remove Bluetooth addresses and personal information before sharing details. For backups and transfer-file locations, see Section 13.

# Page 15

## Section 7: Adding Measurements (continued)

### 7.4 Manual Entry

1. Choose Manual Entry on the Dashboard.

2. Enter the date, 24-hour time, systolic, diastolic and pulse for each reading. Use the calendar where helpful.

3. Add further rows as needed and edit the rows before saving.

4. Review the values and save the batch; then check Measurement History.

Every row must have a unique date and time. An invalid or conflicting row prevents the entire batch from being saved. Manual readings do not have device-recorded movement or heartbeat indicators; these are marked as not recorded.

To remove a reading, select it in Measurement History and choose Delete selected reading. Confirm the reading and session impact. Recently Deleted lets you restore the reading, its note and original session assignment. If it was the last reading, its session returns when the reading is restored. Deleted readings remain recoverable and are not reimported from the monitor or CSV. Restore deleted readings before deleting their session. Previously exported reports do not change.

### 7.5 Import CSV

1. Choose Import CSV, then Choose CSV. Select a comma-separated UTF-8 file with a header row.

2. Check the proposed column mapping. Map date or date/time, systolic, diastolic and pulse; map time separately if needed. Select the correct date format explicitly.

3. Optionally map movement flag, heartbeat flag and measurement note. Flags are 0, 1 or blank for not recorded. Only mapped columns are imported.

4. Choose Preview and review every row and status. Correct invalid data in the source file and preview again; invalid rows prevent import.

5. Choose Import measurements once the preview is satisfactory, then review the outcome and History.

Matching timestamps are skipped as duplicates or conflicts; existing readings and notes are never overwritten. Times can be HH:MM or HH:MM:SS in 24-hour format, or AM/PM.

# Page 17

## Section 9: Morning and Evening Measurement Sessions

### 9.1 What a session means

A session groups readings for a morning or evening occasion. You can assign readings yourself or enable optional automatic grouping for newly saved Bluetooth readings. Always review the assignments: the app cannot verify technique or decide whether a reading belongs to a clinical session.

### 9.2 Optional Bluetooth assignment

In Device Setup, scroll to Bluetooth session assignment. Enter usual wake and bed times in 24-hour HH:MM format, enable Automatically assign new Bluetooth readings and choose Save. It is off until configured. Unsaved changes prompt before leaving or closing. Ensure the monitor clock is correct.

New Bluetooth readings up to 30 minutes apart form a burst within a tracking day beginning at wake time. A burst beginning less than six hours after wake is labelled morning; otherwise it is evening. Historical readings transferred later use the settings in effect at transfer. Review the labels, especially after schedule or clock changes.

The app does not automatically reassign existing readings, manual entries or CSV imports. It does not change completed sessions or extend manually created sessions. Ambiguous or unsafe matches remain unassigned. Select Unassigned in Measurement Sessions to review and assign them. Turning the feature off does not undo earlier assignments. Timing guidance is informational, not medical advice.

### 9.3 Manual session management

Open Measurement Sessions, choose a date and Morning or Evening, and select Start Session. Select the session and one or more readings, then choose Assign / Reassign Selected and confirm any move. Review the summary and choose Finish Selected when ready.

To change assignments in a completed session, first choose Resume Selected. Use Unassign Selected to remove eligible assignments. Delete Selected removes the session after confirmation, but not its readings. Refresh the lists after concurrent changes.

### 9.4 Prompted BP Assistant

The optional Dashboard timer prompts for a first reading after five minutes, waits one minute and then three more before the second. The stopwatch continues while you take the second reading; select Finish session afterwards to stop it and confirm the session has ended. It does not save or detect readings. Ensure actual readings are at least one minute apart and follow your clinician's advice. This timer sequence is not a NICE requirement. Select Show NICE home monitoring guidance (NG136) to read the full guidance in a separate window.

Pink noise optionally plays during the initial rest and the final three-minute interval, not during the one-minute reading period or after the second-reading prompt. Reset restarts the sequence; use the computer's audio controls for volume. If the supplied WAV is unavailable, choose a local WAV when prompted.

Breathing guidance is optional and separate from pink noise. During the first five minutes, it shows settling, natural breathing, a gentle five-second in/out count and a return to normal breathing. Enable it before Spoken guidance to hear the stage instructions; the count is visual. Stop if uncomfortable. Paced breathing may affect readings: follow your clinician's instructions.

On Linux, choose an eSpeak NG voice or optional Piper Cori high. Piper and its voice are installed separately; see Optional natural speech on Linux in the repository README, then reopen the app. When available, Cori is the default, with slower speech and longer sentence pauses; eSpeak remains selectable. Windows offers installed desktop and newer voices. Voice changes apply at the next prompt.

Reading prompts use speech if enabled, otherwise a chime. If speech fails, an error is shown; a failed spoken reading prompt falls back to a chime or system alert. Select eSpeak manually if Piper fails. Linux audio also requires a working output and paplay, pw-play or aplay.

# Page 18

## Section 10: Statistics, Agreed Values and Home Monitoring Assessment

### 10.1 Descriptive statistics and snapshot

Statistics shows the count, average, minimum and maximum of systolic, diastolic and pulse readings in the active Measurement History date range. Change the range in History and reopen Statistics to refresh. Empty ranges show dashes. Averages are rounded to whole numbers, with halves away from zero.

The snapshot plots up to the latest four individual readings in that range. Numbers and arrows run oldest to latest; the adjacent table identifies each reading. Overlapping readings can share a point. The chart expands for outlying values.

The Blood Pressure UK chart uses purple for both numbers below 90/60, green for the reference area, yellow from systolic 120 or diastolic 80, and red from systolic 140 or diastolic 90. A low value (systolic below 90 or diastolic below 60) can appear outside purple. The table considers either number and uses the NHS home high threshold of 135/85, which may fall in yellow. Low+raised and Low+high identify mixed values; Check indicates invalid pressure values.

These are general visual guides, not diagnoses or personal targets. Follow your clinician's advice and seek medical advice for concerns or symptoms. Sources: Blood Pressure UK, What do the numbers mean?; NHS, High blood pressure.

### 10.2 Agreed values

In Settings, enter the systolic and diastolic values agreed with your clinician, then choose Save Values. Both must be positive whole numbers, with systolic greater than diastolic. Previous four-limit ranges are retained and shown, but not automatically converted. Agreed values are needed for reference lines and the full GP report, but not the assessment report. Charts use current values, not a history of earlier targets.

### 10.3 Home Monitoring Assessment

Choose Home Monitoring Assessment on the Dashboard, enter a start date (day 1) and end date, and select Load readings. Review and confirm the readings that belong to the period, including day 1. Calculate assessment to review the average and notes. Confirmed day-one readings remain visible but are excluded from that assessment's average; unselected readings are not included.

The screen flags missing days or sessions, unassigned or date-mismatched sessions, and short intervals. Automatic sessions use wake-based tracking days, including after-midnight readings; other readings use calendar dates. The app cannot verify posture, device accuracy or actual technique. This is not a diagnosis or a claim of NICE compliance.

The selection is temporary. After calculation, choose Preview assessment report to open a separate Home Monitoring Assessment PDF. Review the patient details, average, daily summary, notes and readings, then choose Save reviewed report and confirm your review. The report lists all loaded readings, including those not selected, and includes the medication register and patient-reported events when present.

Its two charts show daily averages and separate morning and evening averages, with up to seven monitoring days per page. Daily averages include all selected readings; AM/PM averages combine selected readings from matching sessions for that period, weighting each reading equally. Gaps mean no selected readings for that day or session. Automatic overnight readings use their tracking day. Day 1 is shown in both charts but remains excluded from the assessment average. Saved agreed values appear as dashed reference lines; if unavailable, save them in Settings and generate a new preview. If readings or assignments change, reload and review the assessment. Closing it discards the selection; saved PDFs remain snapshots.

# Page 20

## Section 12: Generating and Reviewing GP Reports

### 12.1 Before generating a report

Save valid personal details and the systolic and diastolic agreed values in Settings. GP details are optional. Check the patient's identity and discuss the report with a healthcare professional. It is a patient-controlled record, not a clinical assessment. The app does not email reports.

### 12.2 Choose the period and contents

Choose Generate Full GP Report on the Dashboard. Select 24 Hrs (today), Last 7 days, Last 30 days or an inclusive Custom period. A report covers at most one year. The separate Home Monitoring Assessment report is previewed from the assessment window; see Section 10.

Choose whether to include the Statistics snapshot, medication register, patient-reported medication events and their notes, observations, and measurement notes. Statistics is optional and for information only; the descriptive measurement summary is always included.

Choose Preview PDF and review the whole report, patient identity, period and selected sections. Changing any report option invalidates the preview: generate and review a new one before selecting Save reviewed PDF. A later database change does not alter the already generated preview.

### 12.3 Chart and statistics

One landscape page shows the Dashboard's combined blood pressure and pulse chart for the report period. It carries the Dashboard display filter, accessibility palette, daily-average setting and reference-line visibility. The 30-day preset always shows daily averages. The chart filter does not change the report summary or detailed history.

Daily averages include each chart-filtered reading equally, including day 1, and are not session or assessment averages. The optional Statistics snapshot shows up to four latest individual readings in the report period, irrespective of the Dashboard session filter. Its colours and table are an informational visual guide, not a diagnosis.

The report charts use the same marker overlap treatment as the Dashboard: dotted connectors show shifted pulse positions, while outline rings indicate crowded overlaps. The assessment report has its own selected-reading averages and does not copy the visible Dashboard chart.

### 12.4 Privacy and PDF handling

Saved PDFs are snapshots and are not encrypted by the app. Preview files contain patient information; close the viewer and report window to allow cleanup. The app reports cleanup failures and a crash can leave temporary files. Protect files and use a secure channel accepted by the recipient. Windows Arial fonts are required; unsupported text is reported rather than silently altered.

# Page 21

## Section 13: Backups, Data Protection and Recovery

### 13.1 Understanding the files

The packaged beta stores its database at %USERPROFILE%\MeaTabula-Beta\SQLite_UserDate\readings.sqlite3 on Windows. Device and appearance settings and database backups are stored alongside it. Transfer CSV files are in %LOCALAPPDATA%\MeaTabularBP-Beta\readings\tests.

When uninstalling, you can keep these files (the default) or confirm their permanent removal. Files exported elsewhere and Windows Bluetooth pairing are not removed. Silent uninstall keeps the data.

The beta starts with an empty database, separate from earlier installations. Reinstalling or upgrading the beta preserves its own readings. Running from source uses %USERPROFILE%\SQLite_UserDate\readings.sqlite3 and %LOCALAPPDATA%\MeaTabularBP\readings\tests instead.

These files, reports and temporary previews may contain health or identifying information and are not protected by application-level encryption. Restrict computer access, protect backups and use encryption and secure sharing appropriate to your circumstances.

### 13.2 Making and checking backups

Use Settings > Back up database to create a checked backup. Keep an additional protected copy in a separate location, record its date and application version, and periodically check that it is accessible. Close the application before copying database files manually. Include settings and relevant transfer files if needed.

Database upgrades and the beta installer may create verified backups alongside the database. These are useful safeguards but do not replace a separate backup. Older builds may be unable to open upgraded databases.

### 13.3 Recovery precautions

Stop using the affected copy and preserve the current files, even if they appear damaged. Reinstalling the application does not restore the database. An older backup may not contain newer readings or notes. Verify the backup date and compatibility, obtain technical help if uncertain, and review recovered information before resuming use.

# Page 22

## Section 14: Troubleshooting

### 14.1 The application, chart or Statistics appears empty

Check the Windows account and database. Broaden the Measurement History period for Statistics. The Dashboard has an independent period and Display filter; morning and evening modes exclude unassigned readings. Custom dates require Apply. Days without readings have no daily-average point. Enlarge the window if instructed.

### 14.2 A monitor is not found or transfer fails

Check Bluetooth is enabled, the correct monitor is paired in Windows and the monitor is in transfer mode. In Device Setup confirm the model, nearby name and Bluetooth address; a discovered name alone does not prove identity. Retry Find nearby devices or enter the correct address, then retry transfer. Use Show technical details or View error log if needed.

Only Evolv has been tested with this application. Other listed models have basic Omblepy support but need app-level testing. The error log excludes measurements and raw device output.

### 14.3 A Bluetooth reading is unassigned

Check that automatic assignment is enabled and wake and bed times are saved. It applies only to newly saved Bluetooth readings; existing, manual and CSV readings are not automatically reassigned. Ambiguous matches can remain unassigned. Review them using Select Unassigned in Measurement Sessions and assign them manually where appropriate.

### 14.4 Manual or CSV import does not save

For manual entry, check every required value and ensure each date and time is unique and does not conflict with stored readings. An invalid or conflicting row stops the whole batch. For CSV, check UTF-8 encoding, the header, mapped required columns, date format, times and optional flags. Preview again after corrections. Invalid rows stop import; existing timestamps are skipped rather than overwritten.

### 14.5 Assessment or report cannot be previewed

Check saved required personal details, the selected period and the one-year limit. The full GP report also requires agreed values; the assessment report can be previewed without them but will not show reference lines. If assessment data has changed, reload and review the selection. Changing a report option requires a fresh preview before saving. Read any error rather than assuming a PDF was saved.

### 14.6 No pink noise is heard

Tick Pink noise and check the protocol is in the initial rest or final three-minute interval. Playback is silent during the one-minute reading period and after completion. Check computer volume and audio output; if prompted, select an available local WAV file.

# Page 23

## Section 15: Frequently Asked Questions

### Do I need a monitor?

No. You can review saved readings, enter them manually or import a suitable CSV. Bluetooth transfer requires a supported, paired monitor. Only Evolv has been tested with this app; other listed models need further app-level testing.

### Does the timer save readings?

No. It only prompts you and cannot detect a reading or verify technique. Ensure actual readings are at least one minute apart and follow your clinician's instructions. The timer sequence itself is not a NICE requirement.

### Are day-one readings deleted?

No. Confirmed day-one readings remain visible but are excluded from the Home Monitoring Assessment average. The readings remain in the database, and ordinary statistics are unchanged.

### Can I change a session?

Yes. Resume a completed session before changing assignments. Deleting a session removes its classification, not the underlying readings. Bluetooth automatic assignment is optional and should be reviewed.

### Why do the chart and Statistics differ?

The Dashboard and History have separate date filters; Statistics uses History's range. Dashboard session modes include only assigned readings. Daily averages combine readings by calendar date, and the 30 Days preset always uses averages. The snapshot instead shows up to four individual readings. Review the dates and display settings.

### Are snapshot colours a diagnosis?

No. They are a general visual guide, not personal targets or a diagnosis. A low value may fall outside purple, and the NHS home high threshold of 135/85 may fall in yellow. Follow personal advice and discuss concerns with a clinician.

### Does a missing medication event mean a missed dose?

No. Medication events are patient-reported and unverified. A missing event cannot establish whether a dose was taken.

### Does the application send or encrypt my report?

No. Review and save the PDF yourself, protect it, and use a secure channel accepted by the recipient. The app does not email or encrypt the report.

### What does the application version mean?

The About tab shows the installed version. Versions use MAJOR.MINOR.PATCH: major changes may be incompatible, minor changes add features, and patches fix issues. Before version 1.0, minor updates can also include incompatible changes. Alpha and beta suffixes identify pre-releases; the number after each distinguishes successive builds. The Linux edition uses its own version sequence. The installer uses the same version as its application build. Database schema versions are separate.

### A final reminder

Mea Tabula helps organise personal records alongside professional care. It does not diagnose illness, recommend treatment or provide emergency assessment. Seek appropriate professional advice if you are concerned; do not delay assistance because the application is unavailable.
