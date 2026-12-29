/**
 * J.A.R.V.I.S. - OVERENI E-MAILU + UCETY (samostatny Google Apps Script)
 * =======================================================================
 * Tohle je CELÝ obsah souboru Code.gs nového (samostatného) projektu
 * v Google Apps Script – NELEPÍ se do starého scriptu se štítky.
 *
 * JAK NASADIT / AKTUALIZOVAT (pod uctem jarvissys7@gmail.com!):
 *  1. Prihlas se na https://script.google.com JAKO jarvissys7@gmail.com
 *     (odesilatelem bude prave tenhle ucet - kdo je odesilatelem zjistis
 *      volanim .../exec?akce=kdo)
 *  2. Otevri existujici projekt (ten, co ma adresu .../AKfycbwAKBNVFbuTT-...)
 *     a Code.gs PREPIS timhle souborem (Ctrl+A, smaz, vloz)
 *  3. Uloz (Ctrl+S)
 *  4. Deploy -> Manage deployments -> (tusit) Edit -> Version: New version
 *     -> Deploy. ADRESA /exec ZUSTANE STEJNA, nic se neprelucovalo.
 *     (Pri prvnim nasazeni: Deploy -> New deployment -> Web app,
 *      Execute as: Me, Who has access: Anyone)
 *
 * CO TO DELA:
 *   ?akce=kdo                           -> vraci ucet, pod kterym script bezi
 *   ?akce=rychle&hash=...               -> RYCHLE PRIHLASENI: jen heslo (bez
 *                                           e-mailu), haš sedí -> kod poslany
 *                                           na ytbpetrak7@gmail.com
 *   ?akce=overit&email=...              -> vygeneruje 6mistny kod, ulozi ho
 *                                           na 15 minut a posle mailem
 *   ?akce=overKod&email=...&kod=...     -> overi, sedi-li kod (smaze ho)
 *   ?akce=ucet&email=...                -> existuje ucet? + vrati solt
 *   ?akce=vytvor&email=...&solt=...&hash=...&kod=...
 *                                       -> overi kod a ZALOZI ucet
 *                                           (bez spravneho kodu NIC)
 *   ?akce=prihlas&email=...&hash=...    -> overi heslo (posila se haš,
 *                                           ne heslo samo)
 *
 * SDILENE UCETY (web + app):
 *   - registr uctu je TADY (Script Properties), web i desktopova app
 *     se prihlasuji proti tehle adrese - stejny e-mail = stejny ucet
 *   - ulozi se jen { email, solt, hash } - hash = sha-256(solt + '|' + heslo)
 *   - solt je nahodny 32 znaku, hash 64 znaku hex
 *
 * BEZPECNOST:
 *   - na serveru se uklada jen HAŠ hesla a HAŠ kodu (sha-256), nikdy cudzi text
 *   - 1 poslani kodu za 60 s na adresu, globalne max 60 poslani za hodinu
 *   - kod plati 15 minut, pri vytvoreni se smaze (jednorazove pouziti)
 *   - prihlaseni: max 10 spatnych pokusu za 15 minut na ucet
 */

function odpoved(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function sha256hex(text) {
  var b = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, String(text), Utilities.Charset.UTF_8);
  var s = '';
  for (var i = 0; i < b.length; i++) {
    var v = (b[i] < 0 ? b[i] + 256 : b[i]).toString(16);
    s += v.length === 1 ? '0' + v : v;
  }
  return s;
}

function hashKodu(text) { return sha256hex('kod|' + text); }

function klicUctu(email) {
  // bezpecny klic v Script Properties (email je maly, jen precist)
  return 'ucet_' + String(email).toLowerCase().replace(/[^a-z0-9@._+-]/g, '_');
}

function jeFormatEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || ''));
}

// ----- rychle prihlaseni (JEN heslo, bez e-mailu)
// Klient posle haš zadaného hesla, server ho porovná s tady uloženým hašem
// a když sedí, pošle ověřovací kód NA TENHLE E-MAIL (v mailu je jen kód).
// Haš = sha-256(zadaného hesla). Když chceš heslo změnit, přepočítej
// haš nového hesla (sha-256) a hoď ho sem místo týhle hodnoty.
var RYCHLE_EMAIL = 'ytbpetrak7@gmail.com';
var RYCHLE_HASH = '96067a7838cc36a258f11f457d4b0ca2d5fe60b0b92436116853d41eb832b603'; // sha-256 hesla

// posle 6mistny kod mailem (na adrese email) - spolecne pro overit i rychle
function posliKod(email, uloziste, ted) {
  var posledni = Number(uloziste.getProperty('cas_' + email) || 0);
  if (ted - posledni < 60000) {
    return { ok: false, chyba: 'Kód už byl poslán – počkej chvilku a zkus to znovu.' };
  }
  var den = Math.floor(ted / 3600000);
  var pocetKey = 'poslano_' + den;
  var pocet = Number(uloziste.getProperty(pocetKey) || 0);
  if (pocet >= 60) {
    return { ok: false, chyba: 'Příliš mnoho poslaných kódů – zkus to později.' };
  }

  var kod = String(Math.floor(100000 + Math.random() * 900000));
  uloziste.setProperty('kod_' + email, JSON.stringify({ hash: hashKodu(kod), do: ted + 15 * 60000 }));
  uloziste.setProperty('cas_' + email, String(ted));
  uloziste.setProperty(pocetKey, String(pocet + 1));

  MailApp.sendEmail({
    to: email,
    // v e-mailu je JEN samotny kod - zadny pozdrav, vysvetleni ani podpis
    subject: kod,
    body: kod,
    name: 'J.A.R.V.I.S.'
  });
  return { ok: true };
}

function doGet(e) {
  try {
    var p = (e && e.parameter) || {};
    var akce = p.akce || '';

    // kdo je odesilatelem
    if (akce === 'kdo') {
      return odpoved({ ok: true, ucet: Session.getEffectiveUser().getEmail() || '(neurceno)' });
    }

    var povolene = ['rychle', 'overit', 'overKod', 'ucet', 'vytvor', 'prihlas'];
    if (povolene.indexOf(akce) < 0) {
      return odpoved({ ok: false, chyba: 'Neznama akce.' });
    }

    var uloziste = PropertiesService.getScriptProperties();
    var ted = Date.now();

    // ---------- rychle prihlaseni: jen heslo (zadny e-mail od uzivatele)
    if (akce === 'rychle') {
      var hashZadany = String(p.hash || '').trim().toLowerCase();
      if (hashZadany !== RYCHLE_HASH) {
        // ochrana proti hadani: max 10 pokusu za 15 minut
        var rawR = uloziste.getProperty('pokus_rychle');
        var pr = rawR ? JSON.parse(rawR) : { pocet: 0, okno: 0 };
        if (ted - pr.okno > 15 * 60000) pr = { pocet: 0, okno: ted };
        pr.pocet++;
        uloziste.setProperty('pokus_rychle', JSON.stringify(pr));
        if (pr.pocet >= 10) {
          return odpoved({ ok: false, chyba: 'Příliš mnoho pokusů – zkus to za chvilku (15 minut).' });
        }
        return odpoved({ ok: false, chyba: 'Špatné heslo.' });
      }
      uloziste.deleteProperty('pokus_rychle');
      // heslo sedi -> kod prijde na admin e-mail (v mailu je jen samotny kod)
      return odpoved(posliKod(RYCHLE_EMAIL, uloziste, ted));
    }

    var email = String(p.email || '').trim().toLowerCase();
    if (!jeFormatEmail(email)) {
      return odpoved({ ok: false, chyba: 'Neplatny e-mail.' });
    }

    // ---------- poslani kodu
    if (akce === 'overit') {
      return odpoved(posliKod(email, uloziste, ted));
    }

    // ---------- overeni kodu (samo o sobe, smaze ho)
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

    // ---------- existuje ucet? (vrati i solt, at si klient spocita haš)
    if (akce === 'ucet') {
      var rawU = uloziste.getProperty(klicUctu(email));
      if (!rawU) return odpoved({ ok: true, existuje: false });
      var u = JSON.parse(rawU);
      return odpoved({ ok: true, existuje: true, solt: u.solt });
    }

    // ---------- vytvoreni uctu (VYZADUJE platny kod!)
    if (akce === 'vytvor') {
      var kod3 = String(p.kod || '').trim();
      if (!/^\d{6}$/.test(kod3)) {
        return odpoved({ ok: false, chyba: 'Zadej 6místný kód z e-mailu.' });
      }
      var rawK = uloziste.getProperty('kod_' + email);
      if (!rawK) return odpoved({ ok: false, chyba: 'Kód nebyl poslán nebo vypršel.' });
      var zk = JSON.parse(rawK);
      if (ted > zk.do) {
        uloziste.deleteProperty('kod_' + email);
        return odpoved({ ok: false, chyba: 'Kód vypršel (platí 15 minut).' });
      }
      if (zk.hash !== hashKodu(kod3)) {
        return odpoved({ ok: false, chyba: 'Špatný kód.' });
      }
      if (uloziste.getProperty(klicUctu(email))) {
        return odpoved({ ok: false, chyba: 'Tenhle e-mail už má účet – přihlas se.' });
      }
      var solt = String(p.solt || '').trim().toLowerCase();
      var hash = String(p.hash || '').trim().toLowerCase();
      if (!/^[0-9a-f]{32}$/.test(solt) || !/^[0-9a-f]{64}$/.test(hash)) {
        return odpoved({ ok: false, chyba: 'Neplatná data účtu.' });
      }
      uloziste.setProperty(klicUctu(email), JSON.stringify({
        email: email,
        solt: solt,
        hash: hash,
        vytvoreno: new Date().toISOString()
      }));
      uloziste.deleteProperty('kod_' + email);
      uloziste.deleteProperty('cas_' + email);
      return odpoved({ ok: true });
    }

    // ---------- prihlaseni (posila se haš, ne heslo)
    if (akce === 'prihlas') {
      var rawA = uloziste.getProperty(klicUctu(email));
      if (!rawA) return odpoved({ ok: false, chyba: 'E-mail nemá účet.' });
      var a = JSON.parse(rawA);

      var pk = 'pokus_' + klicUctu(email);
      var rawP = uloziste.getProperty(pk);
      var pokusy = rawP ? JSON.parse(rawP) : { pocet: 0, okno: 0 };
      if (ted - pokusy.okno > 15 * 60000) pokusy = { pocet: 0, okno: ted };
      if (pokusy.pocet >= 10) {
        return odpoved({ ok: false, chyba: 'Příliš mnoho pokusů – zkus to za chvilku (15 minut).' });
      }

      var hashZadany = String(p.hash || '').trim().toLowerCase();
      if (a.hash !== hashZadany) {
        pokusy.pocet++;
        if (!pokusy.okno) pokusy.okno = ted;
        uloziste.setProperty(pk, JSON.stringify(pokusy));
        return odpoved({ ok: false, chyba: 'Špatné heslo.' });
      }
      uloziste.deleteProperty(pk);
      return odpoved({ ok: true, email: a.email });
    }
  } catch (err) {
    return odpoved({ ok: false, chyba: 'Chyba na serveru: ' + err });
  }
  return odpoved({ ok: false });
}
