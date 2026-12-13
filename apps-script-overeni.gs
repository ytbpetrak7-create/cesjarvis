/**
 * J.A.R.V.I.S. - OVERENI E-MAILU PRI VYTVARENI UCTU
 * ===================================================
 * Tento kód patří do STEJNÉHO Google Apps Scriptu, který už web používá
 * (ten s adresou .../AKfycbw7-HriQZnx8dAeuIx7aqzaV0bwvoI-rfT1zkH69KJUcExmU5uTVfcqvU2FXav1iugg/exec).
 *
 * JAK NASADIT (2 minuty):
 *  1. Otevri https://script.google.com  -> svuj projekt (ten co ma "zprava" a "pouzit")
 *  2. Do KONCE existujiciho souboru Code.gs prilož tyto funkce (prepis zacatek tohoto souboru)
 *  3. Na ZACATEK existujici funkce doGet(e) pridej DVA radky:
 *
 *        var vysl = overovaciKod(e);
 *        if (vysl) return vysl;
 *
 *  4. Uloz (Ctrl+S) a nasad znovu: Deploy -> Manage deployments -> edit (tužka)
 *     -> Version: New version -> Deploy
 *  5. Zkopiruj novou adresu /exec a zkontroluj, ze je stejna jako WEBAPP_URL v index.html
 *
 * ODESILATEL: e-mail posila Google Apps Script, takze prijde z GMAILU TOHO UCETU,
 * pod kterym script bezi. Kdo to je, zjistis volanim:
 *     .../exec?akce=kdo
 *   (vrati {"ok":true,"ucet":"jmeno@gmail.com"})
 *   Pokud to neni jarvissys7@gmail.com, e-mail prijde z jine adresy - prihlas se
 *   do script.google.com prave uctem jarvissys7 a nasad script znovu.
 *
 * CO TO DELA:
 *   akce=overit&email=...   -> vygeneruje 6mistny kod, ulozi ho na 15 minut
 *                               a posle ho mailem na zadany e-mail
 *   akce=overKod&email=...&kod=...  -> overi, sedi-li kod (1 pokus? ne - vraci jen ok/ne)
 *   bez akce / jina akce    -> vrati null, takze se nic nedeje a puvodni script jede dal
 *
 * BEZPECNOST:
 *   - na serveru se uklada jen HAŠ kodu (sha-256), ne samotny kod
 *   - 1 poslani za 60 s na adresu, globalne max 60 poslani za hodinu
 *   - kod platí 15 minut a po overeni se smaze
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

function overovaciKod(e) {
  try {
    var p = (e && e.parameter) || {};
    var akce = p.akce || '';

    // kdo je odesilatelem (ověření, ze script bezi pod jarvissys7)
    if (akce === 'kdo') {
      return odpoved({ ok: true, ucet: Session.getEffectiveUser().getEmail() || '(neurceno)' });
    }
    // jine akce neresime - vrat null a nech bezet puvodni script
    if (akce !== 'overit' && akce !== 'overKod') return null;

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
      // globalni limit (ochrana proti zneuziti)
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
  return null;
}
