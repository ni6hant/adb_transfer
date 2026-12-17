# ADB Folder Sync

A Windows GUI application for transferring folders from your PC to an Android phone using Android Debug Bridge (ADB).

ADB Folder Sync is designed to make large folder transfers more convenient than traditional MTP transfers. It supports multiple transfer modes, concurrent transfers, adaptive worker tuning, progress tracking, and detailed diagnostic logging.

---

# 1. For Users – Download and Use

You do not need to understand Python, install development tools, or read the source code to use ADB Folder Sync.

## Download

1. Open the [ADB Folder Sync Releases page](https://github.com/ni6hant/adb_transfer/releases).
2. Open the latest release.
3. Download `ADB_Folder_Sync.exe` from the release assets.
4. Run the downloaded EXE.

**You do not need to install Python or Android Platform Tools separately.** The release EXE is intended to include both the Python runtime and Android Platform Tools.

Some Windows PCs may still require an appropriate USB driver for the connected Android phone.

## Requirements

- Windows PC.
- Android phone with USB debugging enabled.
- USB cable capable of data transfer.
- Permission to authorize USB debugging on the phone.

## First-Time Phone Setup

ADB requires USB debugging to be enabled on your Android phone.

1. Open your phone's Settings.
2. Find **About phone**.
3. Locate **Build number** and tap it repeatedly until Developer Options are enabled. The exact steps may vary by manufacturer.
4. Return to Settings and open **Developer options**.
5. Enable **USB debugging**.
6. Connect your phone to your PC using a USB cable.
7. Unlock your phone and accept the USB debugging authorization prompt.

You may see a prompt asking whether to allow USB debugging from this computer. Approve it only if you trust the computer.

## Using the Application

### 1. ADB Executable

The application automatically looks for its bundled ADB executable.

You normally do not need to change this field.

The Browse button is available if you want to use a different `adb.exe`.

### 2. PC Source Folder

Choose the folder on your Windows PC that you want to transfer.

The application transfers files inside this folder and preserves their relative folder structure on the phone.

### 3. Phone Connection

The application attempts to detect connected Android phones automatically when it starts.

You can also click **Connect / Detect phone** to check again.

- If one authorized phone is connected, it is selected automatically.
- If multiple phones are connected, select the desired phone from the dropdown.
- The phone destination controls become available after a phone is selected.

### 4. Phone Destination

Choose the destination folder on your Android phone.

The default destination is:

`/sdcard/Download`

You can type an absolute Android path manually or use **Browse phone…** to navigate through available folders.

For example:

`/sdcard/Download/Photos`

The application creates missing destination directories when necessary.

## Transfer Modes

There are four transfer modes.

### Copy All Without Scanning

Copies every file from the selected PC folder.

- Existing files at matching destination paths are overwritten.
- No destination existence scan is performed.
- Original files on the PC remain untouched.

Use this when you want to transfer everything regardless of whether files already exist.

### Copy Files, Skipping Existing Files

Copies only files whose destination paths do not already exist.

- Existing destination paths are skipped.
- Existing files are not compared by content or size.
- PC originals remain untouched.

Use this when you want to avoid transferring files that are already present on the phone.

### Move All Without Scanning

Copies every file without checking whether it already exists at the destination.

Existing destination files may be overwritten.

After a successful copy, the corresponding PC original is removed according to the selected deletion policy.

There are two deletion policies:

**Delete each file as it is copied**

- Each PC file is deleted immediately after its individual ADB transfer succeeds.
- Files that fail to transfer remain on the PC.
- This is useful when you want to free PC storage progressively.

**Wait until the entire move finishes, then delete the source folder**

- All PC originals are retained while transfers are running.
- The entire source folder is deleted only if every required file copies successfully.
- If any transfer fails or the operation is stopped, the source folder is retained.

Use this option when you want the additional safety of keeping the complete source folder until the transfer finishes successfully.

### Move Files, Skipping Existing Files

Copies only files whose destination paths do not already exist.

- Existing destination paths are skipped.
- Successfully copied PC originals are deleted.
- Failed files remain on the PC.
- Files skipped because they already exist on the phone are not deleted from the PC.

**Important:** Skip modes check whether a destination path exists. They do not compare file contents, sizes, or modification dates.

## Preview Scan

The **Preview scan** button checks which source files already exist at the selected phone destination.

It reports how many files already exist and how many are missing.

A completed preview scan is cached in memory and can be reused when you start a matching transfer.

The cached scan is associated with the source folder, destination folder, and selected device. Changing these invalidates the cache.

Preview scanning is optional. Skip modes can perform their own destination checks when you start a transfer.

## Transfer Progress

During a transfer, the application displays:

- Overall progress.
- Number of files processed.
- Number of files copied.
- Total data copied.
- Number of skipped files.
- Number of failed files.
- Estimated remaining time.

The ETA is calculated using observed transfer throughput, so it may change as transfer speeds fluctuate.

## Transfer Workers

The application can use between **1 and 8 concurrent workers**.

More workers do not necessarily mean faster transfers. Actual performance depends on the phone, USB connection, storage, file sizes, and other factors.

There are two ways to control workers.

### Automatic Worker Calculation

This is the default mode.

- Starts with 3 workers.
- Tests additional worker counts.
- Requires at least a 12% throughput improvement to accept an increase during initial calibration.
- Performs occasional additional speed tests.
- Requires two consecutive positive periodic tests before promoting to a higher worker count.
- Pauses further speed checks for at least two minutes after detecting diminishing returns.

The aim is to find a useful worker count without constantly changing it because of small fluctuations.

### Manual Worker Override

1. Select a worker count from 1 to 8.
2. Enable **Override auto worker calculation**.

The application will use your selected worker count and disable automatic worker tuning.

You can change the selected worker count while a transfer is running.

**Live changes take effect at the next batch boundary.** The current batch finishes using its existing worker count. If you change the setting several times during that batch, the latest selection is used for the next batch.

Disable the override checkbox to return to adaptive worker calculation. The application resumes adaptive tuning from the currently selected count.

The highlighted number indicates the configured worker count.

## Stop Button

Click **Stop** to request that the current operation stop.

The application finishes waiting for active ADB operations before completing the stop. Already completed transfers are retained; unfinished files are not intentionally removed.

For move operations, remember that files successfully copied before stopping may already have been deleted from the PC if you selected the per-file deletion policy.

## Activity Log and Diagnostics

The Activity Log records transfer activity and diagnostic information.

It includes:

- ADB commands and their results.
- Phone detection information.
- Destination directory creation.
- Individual file transfer results.
- Transfer failures and error messages.
- Worker calibration measurements.
- Throughput comparisons.
- Manual worker setting changes.
- Timestamps.

You can use **Save diagnostic log…** to save the log as a text or log file.

If you encounter a problem, save the diagnostic log and include it when reporting the issue.

**Privacy note:** Diagnostic logs may contain device serial numbers, local PC folder paths, and Android destination paths. Review and redact sensitive information before sharing them publicly.

## Important Safety Notes

- The application transfers files from the PC to the Android phone.
- It does not intentionally delete files from the phone.
- Copy modes never delete PC originals.
- Move modes delete PC originals only after the relevant successful copy, subject to the selected deletion policy.
- Skip modes check destination path existence, not file integrity or content equality.
- Always keep a separate backup of important files.

---

# 2. For Developers – Source Code, Architecture and Building

This section is for developers who want to inspect the implementation, modify the application, or build their own EXE.

## Project Overview

ADB Folder Sync is written in Python and uses:

- **Python 3** – Application language.
- **Tkinter** – Graphical user interface.
- **Android Debug Bridge (ADB)** – Communication with Android devices.
- **Threading** – Background operations and concurrent file transfers.
- **ThreadPoolExecutor** – Managing parallel ADB push operations.
- **PyInstaller** – Packaging the application into a standalone Windows executable.

The application primarily uses Python's standard library. PyInstaller is needed for building the EXE.

## Repository Structure

The repository contains the following main files:

| File | Purpose |
|---|---|
| `ADB_Folder_Sync.py` | Main application source code |
| `ADB_Folder_Sync.spec` | PyInstaller specification file |
| `Create_ADB_Folder_Sync_EXE.bat` | Windows build script |
| `README.md` | Project documentation |
| `platform-tools/` | Android SDK Platform Tools used during packaging |

The `platform-tools/` directory is not committed as part of the application source by default. Developers must obtain it separately before building the bundled EXE.

## Application Architecture

### 1. GUI Layer

The interface is implemented using Tkinter and ttk widgets.

The main application class is:

`AdbSyncApp`

It manages:

- Main window and controls.
- ADB executable selection.
- Source and destination paths.
- Connected device selection.
- Transfer mode selection.
- Preview scanning.
- Progress reporting.
- Worker configuration.
- Activity logging.
- Cancellation.

The application starts by creating the Tkinter root window, initializing `AdbSyncApp`, and entering the Tkinter event loop.

### 2. ADB Communication

ADB commands are executed through Python's `subprocess` module.

The central method is:

`_adb()`

It handles:

- Selecting the configured ADB executable.
- Adding the selected device serial using `-s` when appropriate.
- Running the command.
- Capturing standard output and standard error.
- Applying command timeouts.
- Recording return codes.
- Measuring command execution time.
- Logging diagnostic information.

The `_shell()` helper executes Android shell commands through ADB.

The application uses commands for operations such as:

- `adb devices -l` – Detect connected devices.
- `adb shell mkdir -p` – Create destination directories.
- `adb shell test -e` – Check whether a destination path exists.
- `adb shell ls -1p` – Browse phone directories.
- `adb push` – Transfer files to the phone.

ADB push operations have a 900-second timeout.

### 3. Bundled ADB Detection

The function:

`bundled_adb_path()`

determines the default ADB executable location.

It checks the appropriate location depending on whether the application is running as a normal Python script or as a PyInstaller executable.

When packaged, it checks:

1. The PyInstaller extraction directory (`sys._MEIPASS/platform-tools/adb.exe`).
2. A `platform-tools/adb.exe` directory beside the executable.

When running from source, it checks for:

`platform-tools/adb.exe`

beside the Python script.

If no bundled executable is found, it falls back to:

`adb`

This allows the application to use an ADB installation already available on the system PATH.

### 4. Device Detection

Phone detection runs in a background thread.

The application parses the output of:

`adb devices -l`

Only devices in the `device` state are considered authorized and ready.

It also identifies common connection states:

- `unauthorized` – The phone has not authorized this computer.
- `offline` – ADB can see the device, but it is not currently ready.
- `device` – The device is available.

When multiple authorized devices are detected, the user can select the desired device from the dropdown.

### 5. File Discovery and Relative Paths

The `_walk_files()` method recursively enumerates files in the source folder.

Directories and filenames are sorted to provide consistent traversal order.

For each file, the application calculates its path relative to the selected source folder.

Windows separators are converted to forward slashes for Android destination paths.

For example:

PC source:

`D:\Photos\2026\Holiday\image.jpg`

Relative path:

`2026/Holiday/image.jpg`

Phone destination:

`/sdcard/Download/2026/Holiday/image.jpg`

This preserves the source folder's internal directory structure.

### 6. Destination Directory Creation

Before pushing a file, `_push_one()` ensures that its parent directory exists.

The `_ensure_remote_dir()` method uses:

`adb shell mkdir -p`

This allows nested directory structures to be created automatically.

### 7. Preview Scan and Cache

The preview scan is implemented in `_preview_worker()`.

It:

1. Enumerates source files.
2. Calculates each relative destination path.
3. Checks whether the destination path exists.
4. Stores the results in an in-memory dictionary.
5. Updates scan progress.
6. Reports existing and missing files.

The cache is keyed by:

- Normalized absolute source path.
- Android destination path.
- Selected device.

The cache is invalidated when the source folder or selected device changes. Destination changes also invalidate it.

A matching completed preview can be reused by a subsequent skip-mode transfer.

The cache is intentionally in memory; it is not persisted between application sessions.

**Implementation detail:** The existence check uses `test -e`. It does not compare file contents, sizes, checksums, or modification times.

A cached preview can become stale if the phone's destination changes after the scan. Run a new preview when an up-to-date comparison is important.

### 8. Transfer Modes

The transfer logic is primarily implemented in:

`_transfer_worker()`

The four modes are represented internally by:

| Mode | Behavior |
|---|---|
| `copy_all` | Push every source file; overwrite matching destination paths |
| `copy_skip` | Push only files whose destination paths are missing |
| `move_all` | Push every source file and remove PC originals according to the deletion policy |
| `move_skip` | Push only missing destination paths and remove successfully copied PC originals |

Move operations distinguish between immediate per-file deletion and deferred whole-folder deletion.

For deferred deletion, `shutil.rmtree()` is called only after the required files have copied successfully and no transfer failures have been recorded.

### 9. Concurrent Transfers

The application uses:

`concurrent.futures.ThreadPoolExecutor`

Each batch is processed using a worker pool.

Each worker:

1. Checks whether cancellation has been requested.
2. Determines the local file size.
3. Calls `_push_one()` to transfer the file.
4. Removes the local original when the selected move policy requires it.
5. Reports success or failure.

The worker pool is recreated for each batch. This makes it possible to change the configured worker count between batches.

The current implementation uses a maximum of:

`MAX_WORKERS = 8`

### 10. Batch Processing

The `make_batch()` helper prepares the next group of files.

The current implementation:

- Uses a maximum of 24 files per batch.
- Targets approximately 16 MiB of batch data.
- Uses a minimum file count based on the configured worker count, with a minimum of 8 files.
- Ends a batch when its file-count and target-size conditions are met, or when the 24-file cap or end of the job list is reached.

Batches are deliberately limited so that live worker-control changes can be applied without waiting for the entire transfer to finish.

### 11. Adaptive Worker Calculation

The adaptive worker logic is implemented inside `_transfer_worker()`.

Relevant constants:

```python
MAX_WORKERS = 8
MIN_GAIN = 0.12
```

The default starting worker count is 3.

During initial calibration, the application measures throughput at increasing worker counts.

A new worker count is accepted only when the measured throughput improves by at least 12% over the previous best measurement.

When additional workers do not provide the required improvement, calibration stops and the application retains the previous worker count.

After calibration, the application periodically tests whether another worker might improve throughput.

Periodic tuning uses two consecutive positive test results before promoting to the higher worker count.

Further speed checks are separated by at least two minutes. The implementation also waits until at least 1,000 additional processed files have accumulated before the next scheduled retest.

These thresholds are intended to reduce unnecessary worker-count changes caused by temporary speed fluctuations.

The adaptive logic is heuristic. Different phones, cables, storage devices, file sizes, and Android versions can produce different results.

### 12. Manual Worker Override

The worker controls remain enabled during transfers.

The application maintains the selected worker count and override state using a lock:

`worker_config_lock`

The transfer thread reads these settings between batches.

When override is enabled:

- The selected worker count is used.
- Automatic worker calibration and tuning are bypassed.
- The selected worker count is clamped to the supported range of 1–8.

When override is disabled during a transfer:

- Adaptive mode resumes.
- The selected worker count becomes the new starting point.
- A fresh calibration is performed.

Changes made during a batch apply to the next batch, not the currently running one.

### 13. Thread-Safe GUI Updates

Tkinter widgets should be updated from the GUI thread.

To avoid updating widgets directly from background threads, the application uses:

`queue.Queue()`

Background operations put events into the queue.

The GUI periodically checks the queue through:

`_poll_events()`

The queue carries events such as:

- `log`
- `status`
- `devices`
- `scan_progress`
- `copy_progress`
- `workers_status`
- `finish`

This keeps the interface responsive while ADB commands and transfers are running.

### 14. Cancellation

The application uses a `threading.Event` named:

`cancel_event`

The Stop button sets this event.

File enumeration, scanning, and batch processing check the cancellation flag before continuing with additional work.

Active subprocess operations are not forcibly terminated. The application waits for active ADB operations to return before completing the stop operation.

Completed transfers are retained. There is no automatic rollback of files already transferred.

### 15. Diagnostic Logging

The application records timestamps for log entries.

The `_debug()` helper allows background threads to send diagnostic messages through the GUI event queue.

The `_adb()` method records command execution details, including:

- Command line.
- Timeout.
- Execution duration.
- Return code.
- Standard output.
- Standard error.

Transfer diagnostics include:

- Selected device.
- Source and destination paths.
- Transfer mode.
- Worker override state.
- ADB executable path.
- Individual push operations.
- File sizes.
- Transfer results.
- Worker throughput measurements.

The Save diagnostic log button exports the visible Activity Log to a text file.

Logs may contain device serial numbers and local file paths. Avoid publishing unredacted logs.

---

## Setting Up a Development Environment

### Requirements

For development and building:

- Windows 10 or Windows 11.
- Python 3.
- Python launcher (`py`) available on PATH.
- Tkinter included with the Python installation.
- Internet access for installing PyInstaller.
- Android SDK Platform Tools for Windows.

The target user of the finished EXE does not need Python installed.

### 1. Clone the Repository

```bash
git clone https://github.com/ni6hant/adb_transfer.git
cd adb_transfer
```

Alternatively, download the repository as a ZIP and extract it.

### 2. Download Android Platform Tools

Download the official Android SDK Platform Tools for Windows:

https://developer.android.com/tools/releases/platform-tools

Extract the downloaded ZIP.

Create a directory named:

`platform-tools`

in the project root, beside `ADB_Folder_Sync.py` and `Create_ADB_Folder_Sync_EXE.bat`.

Copy the **contents** of Google's extracted `platform-tools` directory into this project directory.

The resulting structure should resemble:

```text
adb_transfer/
│
├── ADB_Folder_Sync.py
├── ADB_Folder_Sync.spec
├── Create_ADB_Folder_Sync_EXE.bat
├── README.md
│
└── platform-tools/
    ├── adb.exe
    ├── AdbWinApi.dll
    ├── AdbWinUsbApi.dll
    └── other Platform Tools files
```

Keep the complete Platform Tools directory contents together. Do not copy only `adb.exe`.

### 3. Run from Source

You can run the application directly using:

```bash
py ADB_Folder_Sync.py
```

When running from source, the application looks for:

`platform-tools/adb.exe`

beside the Python script.

If it is not found, the application falls back to an ADB executable available through PATH.

### 4. Install PyInstaller

Install PyInstaller using:

```bash
py -m pip install --upgrade pyinstaller
```

This step is required only on the developer's build machine.

### 5. Build the Standalone EXE

The recommended build method is to run:

`Create_ADB_Folder_Sync_EXE.bat`

The batch file:

1. Changes the working directory to the project folder.
2. Checks that `platform-tools/adb.exe` exists.
3. Checks that `ADB_Folder_Sync.py` exists.
4. Installs or upgrades PyInstaller.
5. Builds the application in one-file, windowed mode.
6. Bundles the complete `platform-tools` directory into the executable.

The underlying PyInstaller command is:

```bash
py -m PyInstaller --clean --noconfirm --onefile --windowed ^
  --name ADB_Folder_Sync ^
  --add-data "platform-tools;platform-tools" ^
  ADB_Folder_Sync.py
```

The semicolon in the `--add-data` argument is the Windows separator between the source directory and the destination directory inside the packaged application.

### 6. Find the Built EXE

After a successful build, the executable will be located at:

```text
dist/ADB_Folder_Sync.exe
```

The EXE contains:

- Python runtime.
- Application code.
- Required Python libraries.
- Tkinter dependencies.
- Bundled Android Platform Tools files.

The user does not need to install Python or separately download ADB.

PyInstaller's one-file mode extracts bundled files into a temporary runtime directory when the application launches. The application locates bundled ADB through `sys._MEIPASS`.

The EXE may take a little longer to launch than a normal script because of this extraction process.

### 7. Testing the Portable EXE

Before publishing a release:

1. Build the EXE successfully.
2. Copy only `dist/ADB_Folder_Sync.exe` to a separate Windows PC or clean test environment.
3. Confirm that Python is not required.
4. Connect an Android phone with USB debugging enabled.
5. Confirm that the phone is detected.
6. Test a small copy operation.
7. Test a skip-existing operation.
8. Test move behavior carefully using disposable test files.
9. Confirm that diagnostic logging works.

Some Windows installations may still require an appropriate USB driver for the Android device.

---

## Publishing a GitHub Release

Once the EXE has been tested:

1. Open the repository on GitHub.
2. Go to **Releases**.
3. Create a new release.
4. Choose or create a version tag, for example `v1.0.0`.
5. Add a release title and notes.
6. Attach:

   `dist/ADB_Folder_Sync.exe`

7. Publish the release.

Users should only need to download the EXE from the release assets.

There is no need to distribute the Python source, build directory, or separate Platform Tools folder to ordinary users when the EXE has been built with the bundled ADB configuration.

## Troubleshooting for Developers

### `adb.exe` Not Found During Build

Make sure the project contains:

`platform-tools/adb.exe`

The directory must be beside the build batch file.

Also verify that the other files from the official Platform Tools archive have been copied into the same directory.

### PyInstaller Build Fails

Check that:

- Python is installed correctly.
- The `py` launcher works.
- PyInstaller installs successfully.
- The project files are in the expected locations.
- No other process is locking the build output.

Try running the batch file again after resolving the error.

### EXE Opens but Cannot Detect the Phone

Check:

- USB debugging is enabled.
- The phone is unlocked.
- The USB debugging authorization prompt has been accepted.
- The USB cable supports data transfer.
- The Windows USB driver is installed if required.

Use the Activity Log to inspect the ADB detection output.

### EXE Works on the Development PC but Not Another PC

Test the executable without relying on the developer's existing Python or ADB installation.

Check that the complete Platform Tools directory was included in the build and that the EXE was built after the latest source changes.

Also check Windows security software and USB driver availability.

---

## Contributing and Modifying

Developers are welcome to inspect and modify the Python source.

When changing transfer logic, pay particular attention to:

- Move-mode deletion safety.
- Skip-existing behavior.
- Cancellation handling.
- Thread-safe GUI updates.
- Worker-pool lifecycle.
- Live worker configuration.
- ADB subprocess timeouts.
- Diagnostic logging.

For performance changes, test with different phones and file collections. A worker count that performs well on one device may perform poorly on another.

For changes to the packaging process, verify both source execution and standalone EXE execution.

**Always test move operations with disposable files before using them on important data.**

---

## License and Third-Party Components

This project uses Android SDK Platform Tools, including ADB, from Google.

When redistributing a build that includes Platform Tools, review and comply with the applicable Android SDK Platform Tools licensing and distribution terms.

