/**
 * Optional Google Apps Script Instant Drive Watcher for Wrestling Revolution.
 *
 * Setup (script.google.com):
 * 1. Create a new Apps Script project and paste this file.
 * 2. Set Script Property `GITHUB_PAT` with a fine-grained PAT having `Actions: Read and write`
 *    on `tiwari17aditya/yt-wrestlingrevolution3d`.
 * 3. Add a Time-Driven trigger on `checkDriveInputAndTrigger` (Every 5 minutes).
 */

const PARENT_FOLDER_NAME = "youtube-projects";
const PROJECT_FOLDER_NAME = "Wrestling-Revolution";
const INPUT_FOLDER_NAMES = ["Input", "inputs", "Inputs", "input"];
const GITHUB_OWNER = "tiwari17aditya";
const GITHUB_REPO = "yt-wrestlingrevolution3d";
const WORKFLOW_FILE = "scheduled_pipeline.yml";

function getWrestlingInputFolder_() {
  const roots = DriveApp.getFoldersByName(PARENT_FOLDER_NAME);
  if (!roots.hasNext()) return null;
  const projectsFolder = roots.next();

  const wrFolders = projectsFolder.getFoldersByName(PROJECT_FOLDER_NAME);
  if (!wrFolders.hasNext()) return null;
  const wrRoot = wrFolders.next();

  for (const name of INPUT_FOLDER_NAMES) {
    const sub = wrRoot.getFoldersByName(name);
    if (sub.hasNext()) return sub.next();
  }
  return null;
}

function checkDriveInputAndTrigger() {
  const inputFolder = getWrestlingInputFolder_();
  if (!inputFolder) {
    Logger.log("Wrestling-Revolution Input folder not found inside youtube-projects.");
    return;
  }

  const files = inputFolder.getFiles();
  let hasVideo = false;
  while (files.hasNext()) {
    const f = files.next();
    if (!f.isTrashed() && /\.(mp4|mov|mkv|avi)$/i.test(f.getName())) {
      hasVideo = true;
      break;
    }
  }
  if (!hasVideo) return;

  const props = PropertiesService.getScriptProperties();
  const pat = props.getProperty("GITHUB_PAT");
  if (!pat) {
    throw new Error("Missing GITHUB_PAT Script Property.");
  }

  // Avoid duplicate dispatches while an active run is queued or in_progress
  const runsUrl = `https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/actions/runs?per_page=3`;
  const runsResp = UrlFetchApp.fetch(runsUrl, {
    headers: {
      Authorization: `Bearer ${pat}`,
      Accept: "application/vnd.github+json",
    },
    muteHttpExceptions: true,
  });
  if (runsResp.getResponseCode() === 200) {
    const runs = JSON.parse(runsResp.getContentText()).workflow_runs || [];
    if (runs.some((r) => r.status === "queued" || r.status === "in_progress")) {
      Logger.log("Workflow run already queued or active; skipping dispatch.");
      return;
    }
  }

  const dispatchUrl = `https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/actions/workflows/${WORKFLOW_FILE}/dispatches`;
  const resp = UrlFetchApp.fetch(dispatchUrl, {
    method: "post",
    contentType: "application/json",
    headers: {
      Authorization: `Bearer ${pat}`,
      Accept: "application/vnd.github+json",
    },
    payload: JSON.stringify({
      ref: "main",
      inputs: { dry_run: "false", upload: "true", limit: "1" },
    }),
  });
  Logger.log(`Dispatched ${WORKFLOW_FILE}: HTTP ${resp.getResponseCode()}`);
}
