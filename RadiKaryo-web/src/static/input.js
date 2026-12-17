// Drag and drop: a file dropped on a dashed box goes into that box's file input. The visitor chooses SDD/SDR and the
// kind of genome file; a red warning above the box (see "File type warnings") says when the file looks like the other
// type, and RadiKaryo still refuses a mismatch on Submit.
function dropInto(box, input) {
  box.addEventListener('dragover', (event) => { event.preventDefault(); box.classList.add('over'); });
  box.addEventListener('dragleave', () => box.classList.remove('over'));
  box.addEventListener('drop', (event) => {
    event.preventDefault();
    box.classList.remove('over');
    if (event.dataTransfer.files.length) {
      input.files = event.dataTransfer.files;
      input.dispatchEvent(new Event('change', { bubbles: true }));  // Same as choosing it with the button
    }
  });
}
dropInto(document.getElementById('drop'), document.getElementById('file'));
dropInto(document.getElementById('annotation-drop'), document.getElementById('annotation-file'));

// A chosen file (button or drop) is shown in the text box under it, so the visitor sees what will be sent. The file
// itself is still what is sent. Editing the box clears the chosen file, so the edited text is used instead. A very big
// file shows only its first SHOW_LIMIT_MB, with a note, and the box is locked (editing it would drop the rest).
const SHOW_LIMIT_MB = 5;
function showFileIn(input, box) {
  input.addEventListener('change', () => {
    const file = input.files[0];
    box.readOnly = false;
    if (!file) return;
    box.value = 'Reading ' + file.name + '...';
    const limit = SHOW_LIMIT_MB * 1024 * 1024;
    file.slice(0, limit).text().then((contents) => {
      if (input.files[0] !== file) return;                         // Another file was chosen meanwhile
      box.value = contents;
      if (file.size > limit) {
        box.value += '\n\n... Only the first ' + SHOW_LIMIT_MB + ' MB of this ' + (file.size / 1048576).toFixed(1) +
                     ' MB file are shown here; the whole file is used. Choose another file to change it.';
        box.readOnly = true;
      }
      box.scrollTop = 0;
      box.dispatchEvent(new Event('change', { bubbles: true }));   // Lets the "Draw karyograms" check run again
    });
  });
  box.addEventListener('input', () => { input.value = ''; });       // Typed or pasted text replaces the file
}
showFileIn(document.getElementById('file'), document.getElementById('text'));
showFileIn(document.getElementById('annotation-file'), document.getElementById('annotation-text'));

// Demo buttons: fill in the form with an example, without drawing it. The example's text goes into the paste box,
// its file type is ticked under "Input SDD or SDR files", any chosen file is cleared and the hidden "demo" field remembers which
// example it is (so the run's files are named after it). The visitor then clicks "Draw karyograms".
const demoField = document.getElementById('demo');
document.querySelectorAll('.demo-buttons button').forEach((button) => button.addEventListener('click', () => {
  const kind = button.value;                                     // "sdd" or "sdr"
  document.querySelector('input[name=input_file_type][value=' + kind + ']').checked = true;
  document.getElementById('file').value = '';
  const text = document.getElementById('text');
  text.readOnly = false;
  text.value = 'Loading the demo ' + kind.toUpperCase() + ' file...';
  demoField.value = '';
  submitted = false;
  updateDrawButton();
  fetch('/demo/' + kind)
    .then((response) => response.ok ? response.text() : Promise.reject())
    .then((contents) => { text.value = contents; text.scrollTop = 0; demoField.value = kind; })
    .catch(() => { text.value = ''; })
    .finally(updateDrawButton);
}));
// Editing the paste box or choosing a file means it is no longer the demo example.
document.getElementById('text').addEventListener('input', () => { demoField.value = ''; });
document.getElementById('file').addEventListener('change', () => { demoField.value = ''; });

// "User-defined" genome: show the panel for the cytoband/centromere file; hide it for the other genomes.
// (The server ignores that file unless "User-defined" is chosen, so a hidden file is never used.)
const annotation = document.getElementById('annotation');
function showAnnotation() {
  annotation.hidden = !document.querySelector('input[name=genome][value=user]').checked;
}
document.querySelectorAll('input[name=genome]').forEach((radio) => radio.addEventListener('change', showAnnotation));
showAnnotation();       // Browsers keep a chosen radio when the page is reloaded

// htmx ignores answers with an error status (for example 500 or 502), so without this the page would show nothing
// at all when the server fails. Show a short message in the result box instead.
function showServerError(text) {
  document.getElementById('result').innerHTML =
    '<article><header class="error"><strong>Could not draw the karyograms</strong></header><p>' + text + '</p></article>';
}
document.body.addEventListener('htmx:responseError', (event) =>
  showServerError('The server had a problem (error ' + event.detail.xhr.status + '). Please try again later, ' +
                  'or tell the site maintainer if it keeps happening.'));
document.body.addEventListener('htmx:sendError', () =>
  showServerError('Could not reach the server. Check your internet connection and try again.'));

// "Draw karyograms" stays greyed out until everything it needs is given: SDD/SDR data (a chosen file or text in the
// paste box), a file type, a genome and, for "User-defined", the kind of file and the file itself. It is also greyed
// out once clicked, while drawing and after the karyograms are ready, until the visitor changes something in the form
// (after an error it can be clicked again at once). The line under the button says why it is greyed out (browsers
// show no tooltip on a greyed-out button). This only alters the button's disabled state and that line; /run still
// checks everything itself.
const form = document.getElementById('draw').form;
let submitted = false;                                           // True from a click on "Draw karyograms" until a change
function missingForDraw() {
  const checked = (name) => document.querySelector('input[name=' + name + ']:checked');
  if (!document.getElementById('file').files.length && !document.getElementById('text').value.trim())
    return 'Choose an SDD/SDR file or paste its contents first.';
  if (!checked('input_file_type')) return 'Choose SDD or SDR under "Input SDD or SDR files" first.';
  if (!checked('genome')) return 'Choose a genome under "Choose Genome Build" first.';
  if (checked('genome').value === 'user') {
    if (!checked('annotation_kind')) return 'Choose cytoband file or centromere file first.';
    if (!document.getElementById('annotation-file').files.length && !document.getElementById('annotation-text').value.trim())
      return 'Choose or paste your cytoband or centromere file first.';
  }
  return '';
}
// File type warnings. Reads the SDD/SDR text box and the text box of the User-defined genome panel (a chosen file is shown in
// it) and guesses the file type the way RadiKaryo does: an SDD or SDR file starts with "SDD Version" or "SDR Version",
// and a cytoband file has a Giemsa stain (gneg, acen, ...) on most rows while a centromere file has none. When the
// guess differs from the type ticked above the box, a red warning appears above the box; otherwise it is hidden.
// Submit is not blocked. Alters only the two warning lines.
const STAINS = new Set(['gneg', 'gpos25', 'gpos50', 'gpos75', 'gpos100', 'acen', 'gvar', 'stalk']);
function dataFileType(text) {
  const first = text.split('\n').map((line) => line.trim()).find((line) => line !== '') || '';
  if (/^SDD Version/i.test(first)) return 'sdd';
  if (/^SDR Version/i.test(first)) return 'sdr';
  return '';
}
function annotationFileType(text) {
  const rows = text.split('\n').map((line) => line.trim())
    .filter((line) => line && !line.startsWith('#') && !/^(track|browser)\b/.test(line));
  if (!rows.length) return '';
  const stained = rows.filter((line) => line.split(/[\t,]|\s+/).some((field) => STAINS.has(field.trim()))).length;
  return 2 * stained > rows.length ? 'cytoband' : stained === 0 ? 'centromere' : '';
}
function typeWarning(chosen, found) {
  const article = (word) => (/^[aeiou]|^s[dr]/i.test(word) ? 'An ' : 'A ');   // "An SDD", "A cytoband"
  return 'Warning: ' + article(chosen) + chosen + ' file type was specified, but ' + article(found).toLowerCase() +
         found + ' file was selected as input. Did you want to input ' + article(chosen).toLowerCase() + chosen +
         ' file?';
}
function showWarning(id, chosen, found, name) {
  const line = document.getElementById(id);
  const shown = chosen && found && chosen !== found;
  line.hidden = !shown;
  line.textContent = shown ? typeWarning(name(chosen), name(found)) : '';
}
function updateTypeWarnings() {
  const checked = (name) => document.querySelector('input[name=' + name + ']:checked');
  const dataType = checked('input_file_type');
  showWarning('data-warning', dataType && dataType.value, dataFileType(document.getElementById('text').value),
              (type) => type.toUpperCase());
  const kind = checked('annotation_kind');
  showWarning('annotation-warning', kind && kind.value,
              annotationFileType(document.getElementById('annotation-text').value), (type) => type);
}

function updateDrawButton() {
  updateTypeWarnings();
  const draw = document.getElementById('draw');
  const missing = missingForDraw();
  const ready = document.querySelector('#result .actions');      // The "Open karyogram viewer" / summary buttons
  draw.disabled = submitted || missing !== '';
  document.getElementById('draw-hint').textContent =
    missing ? missing
    : submitted && ready ? 'Submitted: open the karyogram viewer or download the summary file below. ' +
                           'Change the data or genome to submit again.'
    : '';
}
function formChanged() { submitted = false; updateDrawButton(); }
form.addEventListener('input', formChanged);
form.addEventListener('change', formChanged);
['drop', 'annotation-drop'].forEach((id) =>
  document.getElementById(id).addEventListener('drop', () => setTimeout(formChanged)));
form.addEventListener('submit', () => { submitted = true; });
// htmx greys out every button while a run is going and turns them back on afterwards, and its event names differ
// between htmx versions. So watch the page itself: when the answer appears in the result box, check again (after an
// error the visitor may want to try again without changing anything, so the button comes back then), and when htmx
// turns the button back on while it should stay greyed out, grey it out again.
new MutationObserver(() => {
  if (document.querySelector('#result .error')) submitted = false;
  updateDrawButton();
}).observe(document.getElementById('result'), { childList: true });
new MutationObserver(() => {
  const draw = document.getElementById('draw');
  if (!draw.disabled && (submitted || missingForDraw() !== '')) updateDrawButton();
}).observe(document.getElementById('draw'), { attributes: true, attributeFilter: ['disabled'] });
updateDrawButton();

// Results overlay, opened by "Open karyogram viewer". Two tabs:
// "Karyograms" (the viewer, in a frame) and "Summary" (the summary file as text, with its download link). Alters the
// overlay's frame, summary text, links and active tab, and stops the page behind from scrolling while it is open.
// Closing it (the x button, Esc, a click on the dimmed backdrop or "Open in new tab") empties the frame.
const overlay = document.getElementById('viewer-overlay');
const overlayFrame = document.getElementById('viewer-frame');
const overlayNewTab = document.getElementById('viewer-newtab');
const summaryText = document.getElementById('summary-text');
const summaryDownload = document.getElementById('summary-download');
let results = { viewer: '', summary: '' };
function showTab(tab) {
  document.querySelectorAll('.overlay-tab').forEach((button) =>
    button.setAttribute('aria-selected', String(button.dataset.tab === tab)));
  overlayFrame.hidden = tab !== 'viewer';
  summaryText.hidden = tab !== 'summary';
  summaryDownload.hidden = tab !== 'summary';
  overlayNewTab.href = tab === 'viewer' ? results.viewer : results.summary + '?view=1';
}
function openResults(link) {
  results = { viewer: link.dataset.viewer, summary: link.dataset.summary };
  overlayFrame.src = results.viewer;
  summaryDownload.href = results.summary;
  document.querySelector('.overlay-tab[data-tab=summary]').hidden = !results.summary;
  summaryText.textContent = 'Loading the summary...';
  if (results.summary)
    fetch(results.summary + '?view=1').then((r) => r.text()).then((text) => { summaryText.textContent = text; });
  showTab('viewer');
  document.body.classList.add('viewer-open');
  overlay.showModal();
}
document.querySelectorAll('.overlay-tab').forEach((button) =>
  button.addEventListener('click', () => showTab(button.dataset.tab)));
overlay.addEventListener('close', () => {
  overlayFrame.src = 'about:blank';
  document.body.classList.remove('viewer-open');
});
document.getElementById('viewer-close').addEventListener('click', () => overlay.close());
overlay.addEventListener('click', (event) => { if (event.target === overlay) overlay.close(); });
overlayNewTab.addEventListener('click', () => overlay.close());
document.body.addEventListener('click', (event) => {
  const link = event.target.closest('a.open-results');
  if (!link) return;
  event.preventDefault();
  openResults(link);
});

// Clear buttons. "Clear" in a dashed box empties that box's chosen file and the text box under it (and unlocks it,
// forgets a demo example), and puts that box's choice back to the one ticked when the page opens (SDD for the data
// box, Cytoband file for the genome file box). "Clear all fields" does both, puts every choice back to the page's
// defaults (SDD, Human T2T-CHM13v2.0, Cytoband file; the User-defined panel closes) and empties the results under
// "Submit", which then stays greyed out until new data is given.
function clearBox(input, box) {
  input.value = '';
  box.value = '';
  box.readOnly = false;
  if (input.id === 'file') demoField.value = '';
}
function resetChoice(name) {
  document.querySelectorAll('input[name=' + name + ']').forEach((radio) => { radio.checked = radio.defaultChecked; });
}
document.getElementById('clear-data').addEventListener('click', () => {
  clearBox(document.getElementById('file'), document.getElementById('text'));
  resetChoice('input_file_type');
  formChanged();
});
document.getElementById('clear-annotation').addEventListener('click', () => {
  clearBox(document.getElementById('annotation-file'), document.getElementById('annotation-text'));
  resetChoice('annotation_kind');
  formChanged();
});
document.getElementById('clear-all').addEventListener('click', () => {
  clearBox(document.getElementById('file'), document.getElementById('text'));
  clearBox(document.getElementById('annotation-file'), document.getElementById('annotation-text'));
  ['input_file_type', 'genome', 'annotation_kind'].forEach(resetChoice);
  showAnnotation();
  document.getElementById('result').innerHTML = '';
  formChanged();
});
