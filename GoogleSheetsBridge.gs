/**
 * PharmaNutri multi-tab Google Sheets database bridge.
 * Deploy as Web App: Execute as Me; access Anyone (where permitted).
 * Store PHARMANUTRI_API_TOKEN in Apps Script > Project Settings > Script Properties.
 *
 * Actions:
 *   list   {sheet}                 -> read records from one tab
 *   replace {sheet, records}       -> replace one tab (used for the editable NutrientLibrary)
 *   seed   {sheets:{tab:[rows]}}   -> initialize EMPTY tabs only; never overwrites existing data
 *   merge  {sheets:{tab:[rows]}}   -> merge source records by first-column key; preserve extra rows/columns
 */
const MAX_ROWS_PER_TAB = 10000;
const PROTECTED_TABS = ['NutrientLibrary'];

function doPost(e) {
  const lock = LockService.getScriptLock();
  try {
    const body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const expected = PropertiesService.getScriptProperties().getProperty('PHARMANUTRI_API_TOKEN');
    if (!expected || !body.token || body.token !== expected) return output_({ok:false, error:'Unauthorized request.'});
    const action = String(body.action || '');

    if (action === 'list') {
      const tab = safeTabName_(body.sheet);
      const sheet = getSheet_(tab);
      const values = sheet.getDataRange().getValues();
      if (values.length < 2) return output_({ok:true, sheet:tab, records:[]});
      const headers = values[0].map(v => String(v));
      const records = values.slice(1).filter(row => row.some(v => String(v == null ? '' : v).trim() !== '')).map(row => {
        const obj = {};
        headers.forEach((h, i) => obj[h] = row[i] == null ? '' : String(row[i]));
        return obj;
      });
      return output_({ok:true, sheet:tab, records:records});
    }

    if (action === 'replace') {
      const tab = safeTabName_(body.sheet);
      if (['NutrientLibrary', 'RawMaterialLibrary'].indexOf(tab) === -1) throw new Error('Replace is restricted to editable libraries: NutrientLibrary and RawMaterialLibrary.');
      if (!Array.isArray(body.records)) throw new Error('Records must be an array.');
      if (body.records.length > MAX_ROWS_PER_TAB) throw new Error('Too many records.');
      lock.waitLock(20000);
      const result = writeRecords_(getSheet_(tab), body.records);
      SpreadsheetApp.flush();
      return output_({ok:true, sheet:tab, saved:result});
    }

    if (action === 'merge') {
      if (!body.sheets || typeof body.sheets !== 'object' || Array.isArray(body.sheets)) throw new Error('Sheets object is required.');
      const mergeAllowed = ['NutrientLibrary','RawMaterialLibrary','MWReference','IUReference','ATEReference','NRVDatabase','BaseMWReference','DetectionRules','PortfolioProductMaster','PortfolioFormulaSourceLines'];
      lock.waitLock(20000);
      const merged = {}, inserted = {};
      Object.keys(body.sheets).forEach(tabName => {
        const tab = safeTabName_(tabName);
        if (mergeAllowed.indexOf(tab) === -1) throw new Error('Merge is not permitted for tab: ' + tab);
        const incoming = body.sheets[tab];
        if (!Array.isArray(incoming)) throw new Error('Each tab must contain an array of records: ' + tab);
        if (incoming.length > MAX_ROWS_PER_TAB) throw new Error('Too many records for ' + tab);
        if (!incoming.length) return;
        const sheet = getSheet_(tab);
        const current = sheet.getDataRange().getValues();
        const oldHeaders = current.length ? current[0].map(v => String(v)) : [];
        const incomingHeaders = Object.keys(incoming[0]);
        if (!incomingHeaders.length) throw new Error('Records must have headers: ' + tab);
        const keyHeader = incomingHeaders[0];
        const headers = oldHeaders.slice();
        incomingHeaders.forEach(h => { if (headers.indexOf(h) === -1) headers.push(h); });
        const rows = current.length > 1 ? current.slice(1).filter(row => row.some(v => String(v == null ? '' : v).trim() !== '')) : [];
        const keyIndex = headers.indexOf(keyHeader);
        const rowByKey = {};
        rows.forEach((row, i) => {
          while (row.length < headers.length) row.push('');
          const key = String(row[keyIndex] == null ? '' : row[keyIndex]).trim();
          if (key) rowByKey[key] = i;
        });
        let addCount = 0, updateCount = 0;
        incoming.forEach((record, i) => {
          const key = String(record[keyHeader] == null ? '' : record[keyHeader]).trim();
          if (!key) throw new Error('Blank merge key in ' + tab + ' record ' + (i + 1));
          let row;
          if (Object.prototype.hasOwnProperty.call(rowByKey, key)) {
            row = rows[rowByKey[key]]; updateCount++;
          } else {
            row = new Array(headers.length).fill('');
            row[keyIndex] = key;
            rowByKey[key] = rows.length;
            rows.push(row); addCount++;
          }
          incomingHeaders.forEach(h => {
            const value = record[h] == null ? '' : String(record[h]);
            if (value !== '') row[headers.indexOf(h)] = safeCell_(value);
          });
        });
        if (rows.length > MAX_ROWS_PER_TAB) throw new Error('Merged row limit exceeded for ' + tab);
        sheet.clearContents();
        sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
        if (rows.length) sheet.getRange(2, 1, rows.length, headers.length).setValues(rows.map(row => {
          while (row.length < headers.length) row.push('');
          return row;
        }));
        sheet.setFrozenRows(1);
        merged[tab] = updateCount; inserted[tab] = addCount;
      });
      SpreadsheetApp.flush();
      return output_({ok:true, merged:merged, inserted:inserted});
    }

    if (action === 'seed') {
      if (!body.sheets || typeof body.sheets !== 'object' || Array.isArray(body.sheets)) throw new Error('Sheets object is required.');
      lock.waitLock(20000);
      const seeded = {}, skipped = {};
      Object.keys(body.sheets).forEach(tabName => {
        const tab = safeTabName_(tabName);
        const records = body.sheets[tabName];
        if (!Array.isArray(records)) throw new Error('Each tab must contain an array of records: ' + tab);
        if (records.length > MAX_ROWS_PER_TAB) throw new Error('Too many records for ' + tab);
        const sheet = getSheet_(tab);
        if (sheet.getLastRow() > 1) {
          skipped[tab] = 'already contains data';
        } else if (!records.length) {
          skipped[tab] = 'no template records';
        } else {
          seeded[tab] = writeRecords_(sheet, records);
        }
      });
      SpreadsheetApp.flush();
      return output_({ok:true, seeded:seeded, skipped:skipped});
    }
    throw new Error('Unsupported action.');
  } catch (err) {
    return output_({ok:false, error:String(err && err.message ? err.message : err)});
  } finally {
    try { lock.releaseLock(); } catch (_) {}
  }
}

function safeTabName_(name) {
  const tab = String(name || '').trim();
  if (!/^[A-Za-z][A-Za-z0-9_ ]{0,49}$/.test(tab)) throw new Error('Invalid sheet name.');
  return tab;
}

function getSheet_(name) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName(name);
  if (!sheet) sheet = ss.insertSheet(name);
  return sheet;
}

function writeRecords_(sheet, records) {
  if (!records.length) {
    sheet.clearContents();
    return 0;
  }
  const headers = Object.keys(records[0]);
  if (!headers.length) throw new Error('Records must have column headers.');
  const rows = records.map(record => headers.map(h => safeCell_(record[h] == null ? '' : record[h])));
  rows.forEach((row, i) => { if (!String(row[0] == null ? '' : row[0]).trim()) throw new Error('Blank first-column key at record ' + (i + 1)); });
  sheet.clearContents();
  sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
  sheet.getRange(2, 1, rows.length, headers.length).setValues(rows);
  sheet.setFrozenRows(1);
  return rows.length;
}

function safeCell_(value) {
  const text = String(value == null ? '' : value);
  return /^[=+@]/.test(text) ? "'" + text : text;
}

function output_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
