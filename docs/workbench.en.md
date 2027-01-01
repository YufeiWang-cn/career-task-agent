# Using the local browser workspace

[简体中文](workbench.md) · **English** · [Home](../README.en.md)

The [v0.4.2 desktop installers](desktop-packages.en.md) use Qt and need no browser. To use the Web workspace, [configure the source environment](usage.en.md) and run `python main.py web` from the repository root. This opens your default browser. Use `python main.py web --career` for Career. After installation, you can replace `python main.py` with `career-task`. The command `python main.py web --check` checks only the interpreter and dependencies.

The browser and CLI share project settings and, within each mode, sessions. The browser shows career reports and their stale status. Run `python main.py cli --career` with the same project and profile to [import a résumé, remove confirmed facts or check export records](career.en.md#cli-commands). You can also ask to export a report in a career chat and confirm the operation. Qt has a file picker, report review and export controls, with separate sessions and profiles for each workspace.

## Everyday actions

In the v0.4.2 Web workspace, select **English** or **简体中文** beside the model picker. Finish the current task or respond to a pending approval first. Switching languages leaves the draft, original conversation and reports intact and never runs a tool again. New templates use the selected language. Text already in the editor stays as written.

Web and Qt remember the same local preference on restart. Other tabs on the same Web service follow the change when they next fetch the workspace state. Drafts stay on the current page. No page refresh is needed.

| Action | How |
| --- | --- |
| Start a task | Select a quick task, edit the example, and press Enter to send. Shift + Enter starts a new line. |
| Find or start a chat | Ctrl + K searches titles and project names. Ctrl + J starts a chat. Drafts stay on this page. |
| Check progress | Expand the plan for step status. Select a tool name to see its result. |
| Stop | Use the stop button in the editor. Cancellation is cooperative. Completed file operations still stand. |
| Read older messages | The latest 60 entries load first. Scroll to the top and load earlier messages. |
| Quit | Press Ctrl + C in the terminal that launched the service. Closing the tab alone leaves it running. |

## Retry saving the current session

A reply can be visible while the conversation is still only in service memory. If the editor shows an unsaved session warning, keep the service running, check free space and write permissions, then choose **Retry save**.

- Saving writes only the chat and plan. It keeps expanded tool cards and older messages in view, leaves the draft unsent and never repeats tools.
- A saved confirmation means the write succeeded, even if refreshing the list failed. No second save is needed.
- If another window changed the file, compare the contents before [saving a local copy](#keep-a-local-copy-after-a-conflict).
- If another tab started a turn or the connection broke during the save, follow the prompt to check the active session. The workspace does not repeat the write automatically.

Reopening the session while the service is still running brings the warning back. **Keep a copy of your draft before refreshing.** Only this page has the unsent text.

## Keep a local copy after a conflict

Suppose the previous reply failed to save and another window continued the same chat. Sending, starting a chat or switching sessions can bring up a warning about an unsaved local conversation.

1. Review the conversation and tool results. The editor keeps a question that has not gone out yet. If tools ran, check what took effect before trying again.
2. Select **Save local copy**. This saves the local chat and plan in a new uncategorized session and leaves the other window’s changes in place. Tool messages carry over, but live status labels belong to the original session.
3. Check that the title marks the copy before continuing. The draft follows you to the copy without entering history or sending automatically. Repeat the original new-chat or switch action if you still need it.

If this fails, check disk space and directory permissions and retry with the page open. If another tab saved a copy or switched sessions, use the sidebar to view the current active session. Unassigned drafts stay cached on the original session’s page. Closing or refreshing loses unsent text. Stopping the service can lose unsaved conversations.

## Tool approvals

![A Web workspace approval for a sample file write](images/approval-en.png)

Check the tool name, destination and arguments. Press Tab to focus the arguments and scroll with the arrow keys. The initial focus is on denying this request.

If another window edits the chat or plan during approval, the workspace stops when it detects the change before execution. If the first write was blocked and the turn has no tool records, the question returns to the editor. Reselect the session in the sidebar and check it. If there are tool records, [save a local copy](#keep-a-local-copy-after-a-conflict) first and check which operations took effect.

| Choice | Result |
| --- | --- |
| Allow once | Execute this operation. Other operations that need approval still ask individually. |
| Deny once or Esc | Skip the current operation and let the model continue. The default after 180 seconds is denial. |
| Stop the turn | Cancel the current request and remaining steps. Completed operations and records remain. |

For example, the model requests three file writes. Allow the first and let it finish, then stop the turn at the second prompt. The interface shows that it is stopping and continues to display results as they arrive. If the stop request could not be delivered, press Stop again.

The three cards end in success, denial and skipped status, in that order. Only the first file reached disk. An uncertain result means an operation may already have gone out. Check the actual outcome before retrying. An empty file read still has a card that explains there was no content.

## Connection and data scope

- The service listens only on `127.0.0.1`, normally on an automatically selected port. Use `python main.py web --no-browser` to display the private URL or `--port 8765` to select a free port. The URL contains a temporary credential. Do not forward it or share screenshots of it.
- The page reads the credential from the URL fragment and clears the fragment. Refreshing reuses the tab’s session storage. Use a new link after restarting the process.
- One process has one active session. After switching, older tabs ask you to reselect a session when sending, changing models or paging. A stop request targets the current request. A delayed signal cannot end the next turn.
- Web and Qt share [tool status paging rules](developers.en.md#page-through-tool-status). One Agent instance keeps the latest 1,024 tool statuses across all sessions in memory. Refresh or switch back to see them. Saved results survive eviction and restart, although old labels may disappear.
- If stopping or failing leaves no turn records, the editor restores the original prompt. After a disconnect, inspect the conversation and files before retrying.
- The service is for one local user. It provides no public hosting, multi-user isolation or replay after a disconnect.
- Static assets ship with the Python package. The UI loads no external fonts or scripts. Conversations still use the configured model and online tools may call third parties.
- See the [narrow window preview](images/narrow-en.png). Web lacks cross-device access, project moves and full patch comparison. For project management or patch review, start in [Qt](usage.en.md#native-desktop-controls). It keeps projects and sessions separate from Web.
