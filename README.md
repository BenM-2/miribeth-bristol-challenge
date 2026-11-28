# Miribeth hackathon pack

Find where in Bristol Miribeth should launch first and which renters to reach first, then build an AI-generated launch campaign for them.

## Start here
1. Read [the challenge brief](CHALLENGE.md): what to build and how it is judged.
2. Read [the message guide](docs/message-guide.md) before you write any campaign copy.
3. Get your data: see [data sources](docs/data-sources.md) and [data/](data/).
4. Check [tools and access](docs/tools-and-access.md) for AI tools and model access.
5. Check [submission and judging](docs/submission-and-judging.md) before you finish.

Use any language or stack. Two teams take this challenge and work independently.

## Repo map
| Path | What it is |
| --- | --- |
| [CHALLENGE.md](CHALLENGE.md) | The full challenge brief |
| [docs/](docs/) | Message guide, data sources, tools and access, submission and judging, original PDF brief |
| [data/](data/) | Where raw data goes (git-ignored) and how to name it |
| [scripts/](scripts/) | Helpers: download data, check data is in place, check campaign copy |
| [tests/](tests/) | Reference checks for the copy checker |
| [submission/](submission/) | Optional place to put your final deliverables |
| [requirements.txt](requirements.txt) | Optional Python starter packages |

## Quick start
# Setup 
## Windows 
Run all commands from the project root.

1. Run setup script:
    ``` powershell
    powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1
    ```

2. if `uv` is not installed it will promt you with:
    ``` powershell
    uv is not installed. Run: winget install --id=astral-sh.uv -e                                                                         
    ```
    Run the command shown, Restart your terminal then run `powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1` again. 
> [!NOTE] 
> If you are using vs code close and open the whole window to ensure the terminal has fully restarted.

3. Once the script finishes, activate the virtual environment:
    ``` powershell
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\.venv\Scripts\Activate.ps1
    ```
    You will need to run this command in each new terminal session. Run `deactivate` to leave the environment 

## Mac

Run all commands from the project root

1. Run setup script:
    ``` bash
        chmod -x setup_darwin.sh
        ./setup_darwin.sh
    ```

2. If UV is not installed then run:
    ``` bash
        brew install pipx && pipx install uv
    ```

3. To activate the venv, run: 
    ``` bash
        source .venv/bin/activate
    ```

    You will need to run this command in each new terminal session. Run `deactivate` to leave the environment 

## Linux (Debian/Ubuntu-based)

Run all commands from the project root.

1. Run setup script:
    ``` bash
    chmod -x setup_ubuntu.sh
    ./setup_ubuntu
    ```

2. If `uv` is not installed it will promt you with:
    ``` bash
    uv is not installed. Run: sudo apt install pipx && pipx install uv
    ```
    Run the command shown, then run `./setup_ubuntu` again. If `uv` isn't found afterwards run `pipx ensurepath` and restart your terminal

3. Once the script finsishes, activate the virtual environment:
    ``` bash 
    source .venv/bin/activate
    ```
    You will need to run this command in each new terminal session. Run `deactivate` to leave the environment 

# Running the webApp
``` bash
uv run flask --app flaskapp.app run
```

Before you submit, you can run the copy checker over your campaign files:
```bash
python scripts/check_message.py submission/
```

## What you must submit
- [ ] Code repository with a README explaining how to re-run the pipeline
- [ ] Map and ranked shortlist of areas and segments
- [ ] Campaign assets for each target segment (plus video, if attempted)
- [ ] Pitch slides for the 3-minute demo

Deadline: **10:00 on day 2**. Demo at **10:15**: 3-minute pitch and 2 minutes of Q&A.

## Sample data and licences
Everything here is open data (mostly Open Government Licence v3.0). Note each dataset's licence in your own README. No personal data about individuals.

## Important!
The tool used to check the wording could wrongly flag the mission statement "Give every UK renter the opportunity to own their home". This line however is approved anc considered correct, and can be used by your team