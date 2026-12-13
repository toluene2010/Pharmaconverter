/** PharmaNutri Google Sheets storage bridge.
 * Deploy as a Web App: Execute as Me; access Anyone.
 * Protect the endpoint with PHARMANUTRI_API_TOKEN in Script Properties.
 */
const SHEET_NAME = 'NutrientLibrary';
const HEADERS = [
  'Nutrient name', 'Category', 'Alternative names / synonyms',
  'Preferred label unit', 'NRV lookup name',
  'NRV available in current EU reference'
];

function doPost(e) {
  const lock = LockService.getScriptLock();
  try {
    const body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const expected = PropertiesService.getScriptProperties().getProperty('PHARMANUTRI_API_TOKEN');
    if (!expected || !body.token || body.token !== expected) {
      return output_({ok:false, error:'Unauthorized request.'});
    }
    const action = String(body.action || '');
    const sheet = getSheet_();
    if (action === 'list') {
      const values = sheet.getDataRange().getValues();
      const rows = values.length > 1 ? values.slice(1) : [];
      const records = rows.filter(r => String(r[0] || '').trim()).map(r => {
        const obj = {};
        HEADERS.forEach((h, i) => obj[h] = String(r[i] == null ? '' : r[i]));
        return obj;
      });
      return output_({ok:true, records:records});
    }
    if (action === 'save') {
      if (!Array.isArray(body.records)) throw new Error('Records must be an array.');
      if (body.records.length > 5000) throw new Error('Maximum 5,000 ingredient records per save.');
      lock.waitLock(20000);
      const seen = {};
      const values = body.records.map(record => {
        const row = HEADERS.map(h => safeCell_(record[h] == null ? '' : record[h]));
        const key = String(row[0]).trim().toLowerCase();
        if (!key) throw new Error('Every record must have an ingredient name.');
        if (seen[key]) throw new Error('Duplicate ingredient name: ' + row[0]);
        seen[key] = true;
        return row;
      });
      sheet.clearContents();
      sheet.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]);
      if (values.length) sheet.getRange(2, 1, values.length, HEADERS.length).setValues(values);
      SpreadsheetApp.flush();
      return output_({ok:true, saved:values.length});
    }
    throw new Error('Unsupported action.');
  } catch (err) {
    return output_({ok:false, error:String(err && err.message ? err.message : err)});
  } finally {
    try { lock.releaseLock(); } catch (_) {}
  }
}

function getSheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName(SHEET_NAME);
  if (!sheet) sheet = ss.insertSheet(SHEET_NAME);
  if (sheet.getLastRow() === 0) sheet.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]);
  return sheet;
}

function safeCell_(value) {
  const text = String(value == null ? '' : value);
  return /^[=+@]/.test(text) ? "'" + text : text;
}

function output_(obj) {
  return HtmlService.createHtmlOutput(JSON.stringify(obj));
}
