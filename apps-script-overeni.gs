/**
 * J.A.R.V.I.S. - OVERENI E-MAILU (samostatny Google Apps Script)
 * ================================================================
 * Tohle je CELÝ obsah souboru Code.gs nového (samostatného) projektu
 * v Google Apps Script – NELEPÍ se do starého scriptu se štítky.
 *
 * JAK NASADIT (pod uctem jarvissys7@gmail.com!):
 *  1. Prihlas se na https://script.google.com JAKO jarvissys7@gmail.com
 *     (odesilatelem bude prave tenhle ucet - kdo je odesilatelem zjistis
 *      volanim .../exec?akce=kdo)
 *  2. Vytvor Novy projekt, do Code.gs vloz tento cely soubor (Ctrl+A, smaz, vloz)
 *  3. Uloz (Ctrl+S)
 *  4. Deploy -> New deployment -> Web app
 *       Execute as: Me
 *       Who has access: Anyone
 *     -> Deploy -> Authorize access (kdyz ukaze "Google neoveril tuto
 *        aplikaci": Advanced -> Go to ... (unsafe) -> Allow) -> Deploy
 *  5. Zkopiruj adresu /exec a pridej ji do WEBAPP_URL v jarvis-web/index.html
 *
 * CO TO DELA:
 *   ?akce=overit&email=...              -> vygeneruje 6mistny kod, ulozi ho
 *                                           na 15 minut a posle mailem
 *   ?akce=overKod&email=...&kod=...     -> overi, sedi-li kod
 *   ?akce=kdo                           -> vraci ucet, pod kterym script bezi
 *
 * BEZPECNOST:
 *   - na serveru se uklada jen HAŠ kodu (sha-256), ne samotny kod
 *   - 1 poslani za 60 s na adresu, globalne max 60 poslani za hodinu
 *   - kod plati 15 minut a po overeni se smaze
 */

function odpoved(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function hashKodu(text) {
  var b = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, String(text), Utilities.Charset.UTF_8);
  var s = '';
  for (var i = 0; i < b.length; i++) {
    var v = (b[i] < 0 ? b[i] + 256 : b[i]).toString(16);
    s += v.length === 1 ? '0' + v : v;
  }
  return s;
}

function doGet(e) {
  try {
    var p = (e && e.parameter) || {};
    var akce = p.akce || '';

    // kdo je odesilatelem
    if (akce === 'kdo') {
      return odpoved({ ok: true, ucet: Session.getEffectiveUser().getEmail() || '(neurceno)' });
    }
    if (akce !== 'overit' && akce !== 'overKod') {
      return odpoved({ ok: false, chyba: 'Neznama akce.' });
    }

    var email = String(p.email || '').trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      return odpoved({ ok: false, chyba: 'Neplatny e-mail.' });
    }

    var uloziste = PropertiesService.getScriptProperties();
    var ted = Date.now();

    // ---------- poslani kodu
    if (akce === 'overit') {
      var posledni = Number(uloziste.getProperty('cas_' + email) || 0);
      if (ted - posledni < 60000) {
        return odpoved({ ok: false, chyba: 'Kód už byl poslán – počkej chvilku a zkus to znovu.' });
      }
      var den = Math.floor(ted / 3600000);
      var pocetKey = 'poslano_' + den;
      var pocet = Number(uloziste.getProperty(pocetKey) || 0);
      if (pocet >= 60) {
        return odpoved({ ok: false, chyba: 'Příliš mnoho poslaných kódů – zkus to později.' });
      }

      var kod = String(Math.floor(100000 + Math.random() * 900000));
      uloziste.setProperty('kod_' + email, JSON.stringify({ hash: hashKodu(kod), do: ted + 15 * 60000 }));
      uloziste.setProperty('cas_' + email, String(ted));
      uloziste.setProperty(pocetKey, String(pocet + 1));

      MailApp.sendEmail({
        to: email,
        subject: 'Potvrzení účtu J.A.R.V.I.S. – kód ' + kod,
        body:
          'Ahoj,\n\n' +
          'kód pro vytvoření účtu na webu J.A.R.V.I.S.:\n\n' +
          '        ' + kod + '\n\n' +
          'Kód platí 15 minut.\n' +
          'Pokud jsi účet nechtěl(a) vytvořit, tenhle e-mail ignoruj – nic se nestane.\n\n' +
          'J.A.R.V.I.S.',
        name: 'J.A.R.V.I.S.'
      });
      return odpoved({ ok: true });
    }

    // ---------- overeni kodu
    if (akce === 'overKod') {
      var kod2 = String(p.kod || '').trim();
      var raw = uloziste.getProperty('kod_' + email);
      if (!raw) return odpoved({ ok: false, chyba: 'Kód nebyl poslán nebo vypršel.' });
      var z = JSON.parse(raw);
      if (ted > z.do) {
        uloziste.deleteProperty('kod_' + email);
        return odpoved({ ok: false, chyba: 'Kód vypršel (platí 15 minut).' });
      }
      if (z.hash !== hashKodu(kod2)) {
        return odpoved({ ok: false, chyba: 'Špatný kód.' });
      }
      uloziste.deleteProperty('kod_' + email);
      uloziste.deleteProperty('cas_' + email);
      return odpoved({ ok: true });
    }
  } catch (err) {
    return odpoved({ ok: false, chyba: 'Chyba na serveru: ' + err });
  }
  return odpoved({ ok: false });
}
