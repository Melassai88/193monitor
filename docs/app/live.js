(() => {
'use strict';
const L = document.documentElement.lang, FR = L === 'fr', B = document.body.dataset.base, V = document.getElementById('vue');
const T = {
 en: {
  now: 'Today', assembly: 'General Assembly', council: 'Security Council', parliaments: 'Parliaments', press: 'Press', states: 'Member States',
  h_now: 'The UN today', c_now: 'Votes, Security Council meetings, parliaments and headlines, as they are published.',
  h_assembly: 'What the General Assembly decides', c_assembly: 'Every resolution since September 2020, with its vote. For recorded votes, click a line to see how each state voted.',
  h_council: 'What the Security Council decides, and what is blocked', c_council: 'Every meeting this year and last year, every veto since 1946.',
  h_parliaments: 'What parliaments say about the UN', c_parliaments: 'Statements that name the UN, chamber by chamber, machine-translated, with the original text and a link to the official record.',
  h_press: 'What the press says about the UN', c_press: 'Headlines that name the UN in newspapers from 23 countries, machine-translated, with the original headline.',
  h_states: 'Where each state stands', c_states: 'Choose a position to see which states have voiced it at the rostrum since 2024, or a state to see its votes and positions.',
  yes: 'In favour', no: 'Against', abs: 'Abstained', out: 'Absent', y1: 'in favour', n1: 'against', a1: n => n === 1 ? 'abstention' : 'abstentions',
  sans: 'Adopted without a vote', play: 'Play the votes', pause: 'Pause', votesde: y => `The ${y} recorded votes, one by one`, reso: 'Resolution',
  legbandeau: 'Bar height: votes against and abstentions', latest: 'Latest from each source', cs: 'Security Council', ag: 'General Assembly', un: 'UN News', pr: 'Press', pa: 'Parliaments', co: 'Contributions',
  paid: (n, a, z) => z > 1 ? `${n} have paid their ${a} contributions to the regular budget in full` : `${n} has paid its ${a} contribution to the regular budget in full`,
  t1: (y) => `of ${y} resolutions adopted without a vote`, t1n: d => `Resolutions adopted from 1 January to ${d}`, t2: y => `${y === 1 ? 'draft' : 'drafts'} vetoed in the Security Council`, t2n: 'Vetoed drafts, by year', t3: a => `states have paid their ${a} contribution in full`, t3n: 'At the end of each year', t4: 'headlines naming the UN in the past 24 hours', t4n: 'Countries with the most headlines',
  all: 'All', voted: 'Put to a vote', unvoted: 'Without a vote', search: 'Search a topic, a number', session: n => `${n}${n % 10 === 1 && n % 100 !== 11 ? 'st' : n % 10 === 2 && n % 100 !== 12 ? 'nd' : n % 10 === 3 && n % 100 !== 13 ? 'rd' : 'th'} session, ${1945 + n}-${1946 + n}`, more: 'Show more', none: 'Nothing matches. Clear the search or change the filter.',
  nonom: 'The library has published the totals of this vote, not yet the names.', nonomav: 'State by state votes are available here from January 2025.', consensus: 'No state asked for a vote: the text was adopted by consensus.', against: 'Against', abstained: 'Abstained', everyone: 'No state voted against or abstained.',
  share: 'Adopted without a vote', upto: d => `Each year, from 1 January to ${d}`, of: 'of',
  res: 'Resolutions', vet: 'Vetoes', veto_by: 'vetoed by', notad: 'Draft not adopted', draft: 'Draft', adopted: 'adopted', prst: 'Statement by the President', vby: 'Vetoed drafts, by year since 1990', lastv: 'Latest vetoes', resby: 'Resolutions adopted, by year',
  allch: 'All chambers', in: y => `Statements in ${y}`, bymonth: y => `Statements naming the UN, by month of ${y}`, orig: 'Original text', nolive: 'Not updated automatically', nolive_t: c => c === 'eu' ? 'The European Parliament’s data service is not answering at the moment. Its data remain those of the study.' : 'This parliament does not allow automatic reading. Its data remain those of the study.', official: 'Official record', unread: 'In the original language', stopped: d => `Source unavailable since ${d}: this is the last reading.`,
  allp: 'All countries', countries: 'By country', claims: 'By claim about the UN', claims_n: 'Most headlines report a fact and make no claim about the UN.', carries: 'Claim carried', since: d => `Headlines since ${d}`,
  demands: 'Positions at the rostrum, 2024-2026', find: 'Find a state', stated: 'states, 2024-2026', maj: 'Voting majority, 134', eur: 'Europe and its allies, 48', aut: 'Others, 11', back: 'All states', grp: {m: 'Votes with the majority of 134 states', u: 'Votes with Europe and its allies, 48 states', a: 'Belongs to neither of the two large voting groups'},
  agree: 'How often it votes with permanent members of the Security Council', agree_n: d => `Share of resolutions on which the two states cast the same vote, January 2025 to ${d}`, close: 'Most similar votes', far: 'Least similar votes', lastvotes: 'Its latest recorded votes', said: 'Its positions at the rostrum, 2024-2026', said_n: 'General debate speeches, held each September. The quotation is the most recent.', nosaid: 'None of the 34 positions tracked was found in its speeches from 2024 to 2026.', contrib: (a, d, m) => `Paid its ${a} contribution in full on ${d}: $${m}`, nocontrib: (a, d) => `Not on the list of states that had paid their ${a} contribution in full on ${d}`, itspress: 'Its press on the UN', itsparl: 'Its parliament on the UN', seeall: 'See all',
  read: 'Read on', src: 'Source', ago_m: n => `${n} min ago`, ago_h: n => `${n} h ago`, load: 'Loading', fail: 'This page could not load its data. Check your connection, then reload the page.', newtab: 'opens in a new tab',
  s_ag: 'United Nations Dag Hammarskjöld Library, read every hour', s_votes: d => `state by state votes up to ${d}, updated with each edition of the study`, s_cs: 'United Nations Dag Hammarskjöld Library, read every hour', s_pr: n => `${n} newspapers that publish an open list of their latest articles, read every hour`, s_pa: n => `records published by ${n} parliaments, read every day; the most recent sittings appear once the chamber has published them`, s_co: 'United Nations Committee on Contributions', s_st: 'general debate speeches, 2024-2026; recorded votes of the General Assembly',
  ia: 'Headlines and excerpts are translated and sorted by artificial intelligence; each link leads to the original.', indep: 'An independent project, not affiliated with or endorsed by the United Nations.', fresh: 'Where the data come from', corpus: 'Source', rhythm: 'Updated', last: 'Latest item', r_h: 'Every hour', r_d: 'Every day', r_s: 'Every September', r_e: 'With each edition of the study', speeches: 'General debate speeches', nominal: 'State by state votes'
 },
 fr: {
  now: 'Aujourd’hui', assembly: 'Assemblée générale', council: 'Conseil de sécurité', parliaments: 'Parlements', press: 'Presse', states: 'États membres',
  h_now: 'L’ONU aujourd’hui', c_now: 'Votes, séances du Conseil de sécurité, parlements et titres de presse, au fil de leur publication.',
  h_assembly: 'Ce que décide l’Assemblée générale', c_assembly: 'Toutes les résolutions depuis septembre 2020, avec leur vote. Pour un vote enregistré, cliquez sur la ligne pour voir la voix de chaque État.',
  h_council: 'Ce que le Conseil de sécurité décide, et ce qui est bloqué', c_council: 'Toutes les séances de cette année et de l’an dernier, tous les vetos depuis 1946.',
  h_parliaments: 'Ce que les parlements disent de l’ONU', c_parliaments: 'Les interventions qui nomment l’ONU, chambre par chambre, traduites automatiquement, avec le texte original et le lien vers le compte rendu officiel.',
  h_press: 'Ce que la presse dit de l’ONU', c_press: 'Les titres qui nomment l’ONU dans les journaux de 23 pays, traduits automatiquement, avec le titre original.',
  h_states: 'Les positions de chaque État', c_states: 'Choisissez une position pour voir quels États l’ont défendue à la tribune depuis 2024, ou un État pour voir ses votes et ses positions.',
  yes: 'Pour', no: 'Contre', abs: 'Abstention', out: 'Absent', y1: 'pour', n1: 'contre', a1: n => n < 2 ? 'abstention' : 'abstentions',
  sans: 'Adoptée sans vote', play: 'Faire défiler les votes', pause: 'Pause', votesde: y => `Les votes enregistrés de ${y}, un par un`, reso: 'Résolution',
  legbandeau: 'Hauteur des barres : votes contre et abstentions', latest: 'Le plus récent, source par source', cs: 'Conseil de sécurité', ag: 'Assemblée générale', un: 'ONU Info', pr: 'Presse', pa: 'Parlements', co: 'Contributions',
  paid: (n, a) => `${n} : contribution ${a} au budget ordinaire payée en totalité`,
  t1: (y) => `des résolutions de ${y} adoptées sans vote`, t1n: d => `Résolutions adoptées du 1er janvier au ${d}`, t2: y => `${y < 2 ? 'projet bloqué' : 'projets bloqués'} par un veto au Conseil de sécurité`, t2n: 'Projets bloqués, par année', t3: a => `États ont payé en totalité leur contribution ${a}`, t3n: 'À la fin de chaque année', t4: 'titres nomment l’ONU depuis 24 heures', t4n: 'Pays où elle fait le plus de titres',
  all: 'Toutes', voted: 'Mises aux voix', unvoted: 'Sans vote', search: 'Chercher un sujet, un numéro', session: n => `${n}e session, ${1945 + n}-${1946 + n}`, more: 'Afficher la suite', none: 'Aucun résultat. Effacez la recherche ou changez de filtre.',
  nonom: 'La bibliothèque a publié le total de ce vote, pas encore les noms.', nonomav: 'Le vote de chaque État est disponible ici depuis janvier 2025.', consensus: 'Aucun État n’a demandé de vote : le texte est adopté par consensus.', against: 'Contre', abstained: 'Abstentions', everyone: 'Aucun État n’a voté contre ni ne s’est abstenu.',
  share: 'Adoptées sans vote', upto: d => `Chaque année, du 1er janvier au ${d}`, of: 'sur',
  res: 'Résolutions', vet: 'Vetos', veto_by: 'bloqué par le veto de', notad: 'Projet non adopté', draft: 'Projet', adopted: 'adoptée', prst: 'Déclaration de la présidence', vby: 'Projets bloqués par un veto, par année depuis 1990', lastv: 'Les derniers vetos', resby: 'Résolutions adoptées, par année',
  allch: 'Toutes les chambres', in: y => `Interventions en ${y}`, bymonth: y => `Interventions qui nomment l’ONU, par mois de ${y}`, orig: 'Texte original', nolive: 'Pas de mise à jour automatique', nolive_t: c => c === 'eu' ? 'Le service de données du Parlement européen ne répond pas en ce moment. Ses données restent celles de l’étude.' : 'Ce parlement n’autorise pas la lecture automatique. Ses données restent celles de l’étude.', official: 'Compte rendu officiel', unread: 'Dans la langue d’origine', stopped: d => `Source indisponible depuis le ${d} : voici le dernier relevé.`,
  allp: 'Tous les pays', countries: 'Par pays', claims: 'Par narratif sur l’ONU', claims_n: 'La plupart des titres rapportent un fait et n’affirment rien sur l’ONU.', carries: 'Narratif porté', since: d => `Titres parus depuis le ${d}`,
  demands: 'À la tribune, de 2024 à 2026', find: 'Chercher un État', stated: 'États, 2024-2026', maj: 'Majorité de vote, 134', eur: 'Europe et ses alliés, 48', aut: 'Autres, 11', back: 'Tous les États', grp: {m: 'Vote avec la majorité de 134 États', u: 'Vote avec l’Europe et ses alliés, 48 États', a: 'N’appartient à aucun des deux grands groupes de vote'},
  agree: 'À quelle fréquence il vote comme des membres permanents du Conseil de sécurité', agree_n: d => `Part des résolutions où les deux États ont émis le même vote, de janvier 2025 au ${d}`, close: 'Votes les plus proches', far: 'Votes les plus éloignés', lastvotes: 'Ses derniers votes enregistrés', said: 'Ses positions à la tribune, 2024-2026', said_n: 'Discours du débat général, chaque mois de septembre. La citation est la plus récente.', nosaid: 'Aucune des 34 positions suivies n’a été trouvée dans ses discours de 2024 à 2026.', contrib: (a, d, m) => `A payé en totalité sa contribution ${a} le ${d} : ${m} dollars`, nocontrib: (a, d) => `Absent, au ${d}, de la liste des États qui ont payé en totalité leur contribution ${a}`, itspress: 'Sa presse sur l’ONU', itsparl: 'Son parlement sur l’ONU', seeall: 'Tout voir',
  read: 'Lu le', src: 'Source', ago_m: n => `il y a ${n} min`, ago_h: n => `il y a ${n} h`, load: 'Chargement', fail: 'Les données de cette page n’ont pas pu être chargées. Vérifiez votre connexion, puis rechargez la page.', newtab: 'nouvel onglet',
  s_ag: 'bibliothèque Dag Hammarskjöld des Nations unies, relue chaque heure', s_votes: d => `vote de chaque État jusqu’au ${d}, complété à chaque édition de l’étude`, s_cs: 'bibliothèque Dag Hammarskjöld des Nations unies, relue chaque heure', s_pr: n => `${n} journaux qui publient une liste ouverte de leurs derniers articles, relus chaque heure`, s_pa: n => `comptes rendus publiés par ${n} parlements, relus chaque jour ; les dernières séances apparaissent quand la chambre les a publiées`, s_co: 'Comité des contributions des Nations unies', s_st: 'discours du débat général, 2024-2026 ; votes enregistrés de l’Assemblée générale',
  ia: 'Titres et extraits sont traduits et classés par intelligence artificielle ; chaque lien mène à l’original.', indep: 'Un projet indépendant, sans lien avec les Nations unies et sans aval de leur part.', fresh: 'D’où viennent les données', corpus: 'Source', rhythm: 'Mise à jour', last: 'Le plus récent', r_h: 'Chaque heure', r_d: 'Chaque jour', r_s: 'Chaque mois de septembre', r_e: 'À chaque édition de l’étude', speeches: 'Discours du débat général', nominal: 'Vote de chaque État'
 }
}[L];

/* ---------- outils ---------- */
const h = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const typo = s => { s = String(s ?? '').replace(/\u2014/g, '-').replace(/([\p{L}\d])'(?=\p{L})/gu, '$1’'); return FR ? s.replace(/ ([:;!?»%])/g, '\u00a0$1').replace(/« /g, '«\u00a0') : s; };
const t = s => h(typo(s));
const url = u => /^https?:\/\//.test(u || '') ? h(u) : '#';
const nb = n => n.toLocaleString(FR ? 'fr-FR' : 'en-GB');
const pc = n => n + (FR ? '\u00a0%' : '%');
const LOC = FR ? 'fr-FR' : 'en-GB';
const D = s => new Date(s.length <= 10 ? s + 'T12:00Z' : s.includes('+') || s.endsWith('Z') ? s : s + 'Z');
const fmt = (s, o) => { let x = D(s).toLocaleDateString(LOC, {timeZone: 'UTC', ...o}); return FR ? x.replace(/^1 /, '1er ') : x; };
const jour = s => fmt(s, {day: 'numeric', month: 'long', year: 'numeric'}), court = s => fmt(s, {day: 'numeric', month: 'long'});
const quand = s => { const m = Math.max(0, Math.round((Date.now() - D(s)) / 6e4)); return m < 60 ? T.ago_m(m) : m < 1440 ? T.ago_h(Math.round(m / 60)) : court(s); };
const lu = s => `${T.read} ${jour(s)}${FR ? ' à ' : ' at '}${D(s).toLocaleTimeString(LOC, {hour: '2-digit', minute: '2-digit'})}`;
const maj = s => s.charAt(0).toUpperCase() + s.slice(1);
const debut = s => /^\p{Ll}/u.test(s) ? '[...] ' + s : s;
const cit = s => FR ? `«\u00a0${t(s)}\u00a0»` : `“${t(s)}”`;
const lien = (u, x) => `<a href="${url(u)}" target="_blank" rel="noopener">${x}</a>`;
const memo = {};
const lire = f => memo[f] ||= fetch(B + f).then(r => { if (!r.ok) throw Error(f); return r.json(); }).catch(e => { delete memo[f]; throw e; });
let S, E, N, CH;                       // socle, États par code, narratifs par numéro
const nom = i => E[i] ? E[i][L] : i === 'EUR' ? S.chambres.eu[L] : i;
const doc = n => /^[AS]\//.test(n) ? `https://docs.un.org/${L}/${encodeURI(n.replace(/\s.*$/, ''))}` : '';

/* ---------- la salle ---------- */
const salle = (cl, moi) => `<svg viewBox="-444 -444 888 460" role="img" aria-label="193">${S.etats.map((e, k) => `<circle cx="${e.x}" cy="${e.y}" r="10.8" data-i="${e.i}" class="${cl(e, k)}${e.i === moi ? ' moi' : ''}"/>`).join('')}</svg>`;
const leg = X => `<div class="leg">${X.map(([c, x]) => `<span><i style="background:var(--${c})"></i>${x}</span>`).join('')}</div>`;
const legvote = r => leg([['cm', `${T.yes}, ${r.t[0]}`], ['cu', `${T.no}, ${r.t[1]}`], ['ca', `${T.abs}, ${r.t[2]}`], ['coff', `${T.out}, ${[...r.v].filter(c => c === 'X').length}`]]);
const voix = v => `<div class="vb"><div class="b">${['Y', 'N', 'A'].map((c, k) => v[k] ? `<i class="${c}" style="flex:${v[k]}"></i>` : '').join('')}</div><span>${v[0]} ${T.y1}, ${v[1]} ${T.n1}, ${v[2]} ${T.a1(v[2])}</span></div>`;
const teindre = (el, r) => el.querySelectorAll('circle').forEach((c, k) => c.setAttribute('class', r.v[k]));
const qui = (r, c) => [...r.v].map((x, k) => x === c ? S.etats[k] : 0).filter(Boolean).sort((a, b) => a[L].localeCompare(b[L], L)).map(e => `<button data-etat="${e.i}">${h(e[L])}</button>`).join(', ');
const titre = r => maj(typo(r[L] || r.en));

/* ---------- fragments ---------- */
const barres = R => `<div class="barres">${R.map(([a, v, m, x, f]) => `<span class="${f ? 'fort' : ''}">${a}</span><span class="p"><i class="${f ? 'f' : ''}" style="width:${Math.max(0, Math.min(100, 100 * v / m))}%"></i></span><b class="${f ? 'fort' : ''}">${x}</b>`).join('')}</div>`;
const tete = v => `<h1>${T['h_' + v]}</h1><p class="chapo">${T['c_' + v]}</p>`;
const source = (x, d) => `<p class="note pied">${T.src}${FR ? '\u00a0:' : ':'} ${x}.${d ? ` ${lu(d)}.` : ''}</p>`;
const titreDe = (x, Lu) => { const z = Lu[x.id]; return z ? z[FR ? 0 : 1] : x.t; };
const presseLi = (x, Lu, k = 1) => { const z = Lu[x.id], n = z && N[z[2]];
  return `<li><div class="meta"><span>${h(nom(S.presse[x.p]))}</span><span>${h(x.n)}</span><span>${quand(x.d)}</span></div><p class="t">${lien(x.u, t(titreDe(x, Lu)))}</p>${x.lg !== L && z ? `<p class="o" lang="${h(x.lg)}" dir="auto">${h(x.t)}</p>` : x.lg !== L ? `<p class="o">${T.unread}</p>` : ''}${n && k ? `<p class="n">${T.carries}${FR ? '\u00a0:' : ':'} <button data-narratif="${n.k}">${cit(n[L])}</button></p>` : ''}</li>`; };
const parlLi = (e, code, Lu) => { const z = Lu[e.id], c = S.chambres[code];
  return `<li><div class="meta"><span>${h(nom(c.i))}</span>${e.o ? `<span>${h(e.o)}${e.g && e.g.length < 40 ? `, ${h(e.g)}` : ''}</span>` : ''}<span>${jour(e.d)}</span></div>${z ? `<p class="t">${cit(debut(z[FR ? 0 : 1]))}</p>` : `<p class="t" lang="${h(e.lg)}" dir="auto">${h(e.t.slice(0, 260))}…</p><p class="o">${T.unread}</p>`}<p class="o">${e.u ? lien(e.u, T.official) : ''}</p>${z ? `<details><summary class="o">${T.orig}</summary><p lang="${h(e.lg)}" dir="auto">${h(e.t)}</p></details>` : ''}</li>`; };
const PV = {CHN: 1, FRA: 1, RUS: 1, GBR: 1, USA: 1};
const et = X => X.length < 2 ? X.join('') : X.slice(0, -1).join(', ') + (FR ? ' et ' : ' and ') + X[X.length - 1];
const issue = (i, VM) => { const v = i.v && `${i.v[0]} ${T.y1}, ${i.v[1]} ${T.n1}, ${i.v[2]} ${T.a1(i.v[2])}`, a = lien(doc(i.n), h(i.n.replace(/^S\/RES\/(\d+)\(.*$/, '$1')));
  if (i.t === 'res') return `${T.reso} ${a} ${T.adopted}${FR ? '\u00a0:' : ':'} ${v}`;
  if (i.t === 'veto') return `<i class="pastille N"></i>${T.draft} ${a} ${T.veto_by} ${et((VM[i.n] || []).map(x => h((FR ? {CHN: 'la ', FRA: 'la ', RUS: 'la ', GBR: 'du ', USA: 'des '}[x] || '' : x === 'USA' || x === 'GBR' ? 'the ' : '') + nom(x)))).replace('veto de du', 'veto du').replace('veto de des', 'veto des')}${FR ? '\u00a0:' : ':'} ${v}`;
  if (i.t === 'rejet') return `${T.notad} (${a})${FR ? '\u00a0:' : ':'} ${v}`;
  return `${T.prst} ${a}`; };
const compte = (r, DE) => { const m = /(\d+)/.exec(r.p || ''), z = m && DE.seances[m[1]] && DE.seances[m[1]][L]; return z ? `<p class="o">${lien(z[1], t(maj(z[0])))}</p>` : ''; };
const contracte = s => s.replace(/veto de du /g, 'veto du ').replace(/veto de des /g, 'veto des ').replace(/ et du /g, ' et du ').replace(/ et la /g, ' et de la ').replace(/, la /g, ', de la ');
const vm = X => Object.fromEntries(X.v.map(v => [v.n.split(' ')[0], v.par]));

/* ---------- aujourd'hui ---------- */
let film = 0;
async function now() {
  const [VO, AG, CS, VE, CO, PR, LP, PA, LA, DE] = await Promise.all(['votes', 'assemblee', 'conseil', 'vetos', 'contributions', 'presse', 'lu_presse', 'parlements', 'lu_parlements', 'depeches'].map(f => lire(f + '.json')));
  const an = VO.r[0].d.slice(0, 4), R = VO.r.filter(r => r.d.startsWith(an)).reverse(), VM = vm(VE);
  const P = PR.titres.filter(x => (LP[x.id] || [0, 0, 0, 1])[3]), res = AG.sessions[Math.max(...Object.keys(AG.sessions))].concat().sort((a, b) => b.d.localeCompare(a.d) || b.n.localeCompare(a.n, 'en', {numeric: true}))[0];
  const anc = Math.max(...Object.keys(CS.annees)), se = CS.annees[anc][0] || CS.annees[anc - 1][0];
  const anp = Object.keys(CO.annees).sort().pop(), pays = Object.entries(CO.annees[anp]).sort((a, b) => b[1][0].localeCompare(a[1][0])), dp = pays.length ? pays[0][1][0] : null, qp = pays.filter(x => x[1][0] === dp).map(x => nom(x[0]));
  const pl = Object.entries(PA).flatMap(([c, x]) => x.i.map(e => [c, e])).sort((a, b) => b[1].d.localeCompare(a[1].d) || !!LA[b[1].id] - !!LA[a[1].id])[0], p0 = P.find(x => LP[x.id]) || P[0], zp = LA[pl[1].id];
  const li = (d, q, f, x) => [d, `<li><div class="q"><b>${q}</b>${f}</div><div>${x}</div></li>`];
  const F = [
    li(se.d + 'T18:00', T.cs, court(se.d), `<p>${t(maj(se[L]))}</p>${compte(se, DE)}${se.i.map(i => `<p class="note">${contracte(issue(i, VM))}</p>`).join('')}`),
    li(res.d + 'T17:00', T.ag, court(res.d), `<p>${lien(doc(res.n), t(titre(res)))}</p><p class="note">${res.v ? `${res.v[0]} ${T.y1}, ${res.v[1]} ${T.n1}, ${res.v[2]} ${T.a1(res.v[2])}` : T.sans}</p>`),
    li(DE[L][0].d, T.un, quand(DE[L][0].d), `<p>${lien(DE[L][0].u, t(DE[L][0].t))}</p>`),
    li(p0.d, T.pr, quand(p0.d), `<p>${lien(p0.u, t(titreDe(p0, LP)))}</p><p class="note">${h(p0.n)}, ${h(nom(S.presse[p0.p]))}</p>`),
    li(pl[1].d + 'T12:00', T.pa, court(pl[1].d), `<p>${zp ? cit(zp[FR ? 0 : 1]) : h(pl[1].t.slice(0, 200))}</p><p class="note">${pl[1].o ? h(pl[1].o) + ', ' : ''}${h(nom(S.chambres[pl[0]].i))}</p>`),
    ...(dp ? [li(dp + 'T10:00', T.co, court(dp), `<p>${t(T.paid(et(qp), anp, qp.length))}</p>`)] : [])
  ].sort((a, b) => b[0].localeCompare(a[0])).map(x => x[1]);
  const A = AG.annees, ya = AG.dernier.slice(0, 4), ys = Object.keys(A).slice(-4).reverse(), sv = y => Math.round(100 * (A[y].rj - A[y].vj) / A[y].rj);
  const pv = y => VE.v.filter(v => v.d.startsWith(y)).length, yv = String(anc), y4 = [0, 1, 2, 3].map(k => String(yv - k)), mv = Math.max(...y4.map(pv), 1);
  const h24 = P.filter(x => Date.now() - D(x.d) < 864e5), par = {}; h24.forEach(x => par[x.p] = (par[x.p] || 0) + 1); const top = Object.entries(par).sort((a, b) => b[1] - a[1]).slice(0, 4);
  const c4 = Object.entries({...Object.fromEntries(Object.entries(S.contributions).map(([a, x]) => [a, x[0]])), [anp]: pays.length}).sort((a, b) => b[0] - a[0]).slice(0, 4);
  V.innerHTML = `${tete('now')}
  <div class="g2 egal"><section class="carte"><h2>${T.votesde(an)}</h2><div class="hemi">${salle(() => '')}<b class="coeur" id="oui"></b></div><div id="lg"></div><p class="titre-vote" id="tv"></p><p class="sous-vote" id="sv"></p>
    <div class="defile"><div class="bandeau" aria-hidden="true">${R.map((r, k) => `<i data-k="${k}"><b class="ab" style="height:${100 * r.t[2] / 193}%"></b><b class="n" style="height:${100 * r.t[1] / 193}%"></b></i>`).join('')}</div>
    <input type="range" id="cur" min="0" max="${R.length - 1}" value="${R.length - 1}" aria-label="${T.votesde(an)}"><div class="bornes"><span>${court(R[0].d)}</span><button class="bouton" id="film">${T.play}</button><span>${court(R[R.length - 1].d)}</span></div><p class="note" style="text-align:center;margin:.5rem 0 0">${T.legbandeau}</p></div></section>
  <section class="carte"><h2>${T.latest}</h2><ul class="fil">${F.join('')}</ul></section></div>
  <div class="g4">
    <section class="carte tuile"><span class="n">${pc(sv(ya))}</span><p>${T.t1(ya)}</p>${barres(ys.map((y, k) => [y, sv(y), 100, pc(sv(y)), !k]))}<p class="note" style="margin-top:.6rem">${T.t1n(court(AG.dernier))}</p></section>
    <section class="carte tuile"><span class="n">${pv(yv)}</span><p>${T.t2(pv(yv))}</p>${barres(y4.map((y, k) => [y, pv(y), mv, pv(y), !k]))}<p class="note" style="margin-top:.6rem">${T.t2n}</p></section>
    <section class="carte tuile"><span class="n">${pays.length}</span><p>${T.t3(anp)}</p>${barres(c4.map(([y, n], k) => [y, n, 193, n, !k]))}<p class="note" style="margin-top:.6rem">${T.t3n}</p></section>
    <section class="carte tuile"><span class="n">${h24.length}</span><p>${T.t4}</p>${barres(top.map(([p, n]) => [h(nom(S.presse[p])), n, top[0][1], n, 0]))}<p class="note" style="margin-top:.6rem">${T.t4n}</p></section></div>
  <section class="carte" style="margin-top:1rem"><h2>${T.fresh}</h2><table class="table" style="margin-top:.5rem"><thead><tr><th>${T.corpus}</th><th>${T.last}</th><th class="cache">${T.rhythm}</th></tr></thead><tbody>
    ${[[T.ag, AG.dernier, T.r_h], [T.nominal, VO.jusqu_au, T.r_e], [T.cs, se.d, T.r_h], [T.co, dp, T.r_h], [T.un, DE[L][0].d, T.r_h], [`${T.pr}, ${nb(PR.lisibles)} ${FR ? 'journaux dans 23 pays' : 'newspapers in 23 countries'}`, p0.d, T.r_h], [FR ? `${Object.keys(PA).length} parlements` : `${Object.keys(PA).length} parliaments`, pl[1].d, T.r_d], [T.speeches, null, T.r_s]].map(([a, d, r]) => `<tr><td>${a}</td><td>${d ? jour(d) : (FR ? 'septembre 2026' : 'September 2026')}</td><td class="cache">${r}</td></tr>`).join('')}</tbody></table>
    <p class="note" style="margin:.8rem 0 0">${lu(PR.lu)}. ${T.ia}</p></section>`;
  const q = s => V.querySelector(s), cur = q('#cur'), bs = [...V.querySelectorAll('.bandeau i')];
  const voir = k => { const r = R[k]; cur.value = k; teindre(q('.hemi'), r); q('#oui').textContent = r.t[0]; q('#lg').innerHTML = legvote(r); q('#tv').innerHTML = t(titre(r)); q('#sv').innerHTML = `${lien(doc(r.n), h(r.n))}, ${jour(r.d)}`; bs.forEach((b, j) => b.classList.toggle('ici', j === k)); };
  const stop = () => { clearInterval(film); film = 0; const b = q('#film'); if (b) b.textContent = T.play; };
  voir(R.length - 1);
  cur.oninput = () => { stop(); voir(+cur.value); };
  q('.bandeau').onclick = e => { const b = e.target.closest('[data-k]'); if (b) { stop(); voir(+b.dataset.k); } };
  q('#film').onclick = () => { if (film) return stop(); q('#film').textContent = T.pause; if (+cur.value === R.length - 1) voir(0); film = setInterval(() => { if (!q('#cur') || +cur.value >= R.length - 1) return stop(); voir(+cur.value + 1); }, 420); };
}

/* ---------- Assemblée ---------- */
async function assembly() {
  const [AG, VO] = await Promise.all([lire('assemblee.json'), lire('votes.json')]), NO = Object.fromEntries(VO.r.map(r => [r.n, r]));
  const ses = Object.keys(AG.sessions).map(Number).concat(AG.avant).sort((a, b) => b - a), A = AG.annees, ys = Object.keys(A).reverse();
  let s = ses[0], f = 'all', q = '', n = 40, sel = null, LI = [];
  V.innerHTML = `${tete('assembly')}<div class="g2"><section class="carte"><div class="outils"><input type="search" id="q" placeholder="${T.search}" aria-label="${T.search}"><select id="s" aria-label="Session">${ses.map(x => `<option value="${x}">${T.session(x)}</option>`).join('')}</select><div class="choix" id="f">${['all', 'voted', 'unvoted'].map(x => `<button data-f="${x}" class="${x === 'all' ? 'ici' : ''}">${T[x]}</button>`).join('')}</div></div><div id="li"></div></section>
    <div class="colle"><section class="carte" id="det"></section><section class="carte" style="margin-top:1rem"><h2>${T.share}</h2><p class="note" style="margin:.1rem 0 .6rem">${T.upto(court(AG.dernier))}</p>${barres(ys.map((y, k) => { const p = Math.round(100 * (A[y].rj - A[y].vj) / A[y].rj); return [y, p, 100, `${pc(p)}, ${A[y].rj - A[y].vj} ${T.of} ${A[y].rj}`, !k]; }))}</section></div></div>${source(`${T.s_ag}${FR ? ' ;' : ';'} ${T.s_votes(jour(VO.jusqu_au))}`, AG.lu)}`;
  const $ = x => V.querySelector(x);
  const detail = r => { sel = r.n; const v = NO[r.n];
    $('#det').innerHTML = `<h2>${t(titre(r))}</h2><p class="note" style="margin:.2rem 0 .7rem">${lien(doc(r.n), h(r.n))}, ${jour(r.d)}</p>` + (v ? `<div class="hemi">${salle((e, k) => v.v[k])}<b class="coeur">${v.t[0]}</b></div>${legvote(v)}${v.t[1] ? `<p class="noms"><b>${T.against}${FR ? '\u00a0:' : ':'}</b> ${qui(v, 'N')}</p>` : ''}${v.t[2] ? `<p class="noms"><b>${T.abstained}${FR ? '\u00a0:' : ':'}</b> ${qui(v, 'A')}</p>` : ''}${!v.t[1] && !v.t[2] ? `<p class="noms">${T.everyone}</p>` : ''}`
      : r.v ? `${voix(r.v)}<p class="defaut">${r.d < '2025' ? T.nonomav : T.nonom}</p>` : `<p class="defaut">${T.consensus}</p>`);
    V.querySelectorAll('.ligne').forEach(b => b.classList.toggle('ici', b.dataset.n === sel)); };
  const liste = () => { const m = q.toLowerCase().split(/\s+/).filter(Boolean), X = LI.filter(r => (f === 'all' || (f === 'voted') === !!r.v) && m.every(w => (r.n + ' ' + r[L]).toLowerCase().includes(w)));
    $('#li').innerHTML = X.length ? X.slice(0, n).map(r => `<button class="ligne${r.n === sel ? ' ici' : ''}" data-n="${h(r.n)}"><span class="note">${court(r.d)}, ${h(r.n)}</span><br>${t(titre(r))}${r.v ? voix(r.v) : `<div class="sansvote">${T.sans}</div>`}</button>`).join('') + (X.length > n ? `<p style="text-align:center;margin:.8rem 0 0"><button class="bouton" id="plus">${T.more} (${X.length - n})</button></p>` : '') : `<p class="defaut">${T.none}</p>`; };
  const charger = async () => { LI = (AG.sessions[s] || await lire(`sessions/${s}.json`)).concat().sort((a, b) => b.d.localeCompare(a.d) || b.n.localeCompare(a.n, 'en', {numeric: true})); n = 40; liste(); detail(LI.find(r => NO[r.n]) || LI[0]); };
  await charger();
  $('#q').oninput = e => { q = e.target.value; n = 40; liste(); };
  $('#s').onchange = e => { s = +e.target.value; charger(); };
  $('#f').onclick = e => { const b = e.target.closest('[data-f]'); if (!b) return; f = b.dataset.f; n = 40; V.querySelectorAll('#f button').forEach(x => x.classList.toggle('ici', x === b)); liste(); };
  $('#li').onclick = e => { if (e.target.id === 'plus') { n += 60; return liste(); } const b = e.target.closest('.ligne'); if (b) { detail(LI.find(r => r.n === b.dataset.n)); if (innerWidth < 861) $('#det').scrollIntoView({block: 'start'}); } };
}

/* ---------- Conseil ---------- */
async function council() {
  const [CS, VE, DE] = await Promise.all([lire('conseil.json'), lire('vetos.json'), lire('depeches.json')]), VM = vm(VE), an = Object.keys(CS.annees).sort().reverse(); let y = an[0], f = 'all', n = 30;
  const C = {}; VE.v.forEach(v => { const a = +v.d.slice(0, 4); C[a] = (C[a] || 0) + 1; }); const Y = [...Array(+an[0] - 1989)].map((_, k) => 1990 + k), mx = Math.max(...Y.map(a => C[a] || 0));
  const RC = {...Object.fromEntries(Object.entries(S.resolutions_conseil).map(([a, x]) => [a, x[0]]))}; an.forEach(a => RC[a] = Math.max(RC[a] || 0, CS.annees[a].reduce((z, r) => z + r.i.filter(i => i.t === 'res').length, 0)));
  const R6 = Object.keys(RC).sort().slice(-7).reverse(), mr = Math.max(...R6.map(a => RC[a]));
  V.innerHTML = `${tete('council')}<div class="g2"><section class="carte"><div class="outils"><div class="choix" id="y">${an.map((a, k) => `<button data-y="${a}" class="${k ? '' : 'ici'}">${a}</button>`).join('')}</div><div class="choix" id="f">${[['all', T.all], ['res', T.res], ['veto', T.vet]].map(([k, x], j) => `<button data-f="${k}" class="${j ? '' : 'ici'}">${x}</button>`).join('')}</div></div><ul class="liste" id="li"></ul><p style="text-align:center;margin:.6rem 0 0"><button class="bouton" id="plus">${T.more}</button></p></section>
  <div class="colle"><section class="carte"><h2>${T.vby}</h2><div class="col">${Y.map(a => `<i class="${a === +an[0] ? 'f' : ''}" style="height:${100 * (C[a] || 0) / mx}%" data-b="${a}${FR ? '\u00a0:' : ':'} ${C[a] || 0}"></i>`).join('')}</div><div class="axe"><span>1990</span><span>${an[0]}</span></div></section>
  <section class="carte" style="margin-top:1rem"><h2>${T.lastv}</h2><table class="table" style="margin-top:.4rem"><tbody>${VE.v.slice(0, 7).map(v => `<tr><td style="white-space:nowrap">${jour(v.d)}</td><td>${t(maj(v[L]))}<br><span class="note"><i class="pastille N"></i>${v.par.map(x => h(nom(x))).join(', ')}, ${lien(doc(v.n), h(v.n.split(' ')[0]))}</span></td></tr>`).join('')}</tbody></table></section>
  <section class="carte" style="margin-top:1rem"><h2 style="margin-bottom:.6rem">${T.resby}</h2>${barres(R6.map((a, k) => [a, RC[a], mr, RC[a], !k]))}</section></div></div>${source(T.s_cs, CS.lu)}`;
  const $ = x => V.querySelector(x), liste = () => { const X = CS.annees[y].filter(r => f === 'all' || r.i.some(i => i.t === f)); $('#li').innerHTML = X.slice(0, n).map(r => `<li><div class="meta"><span>${court(r.d)}</span><span>${lien(doc(r.n), h(r.n.split(' ')[0]))}</span></div><p class="t">${t(maj(r[L]))}</p>${compte(r, DE)}${r.i.map(i => `<p class="o">${contracte(issue(i, VM))}</p>`).join('')}</li>`).join('') || `<li class="defaut">${T.none}</li>`; $('#plus').hidden = X.length <= n; };
  liste();
  V.querySelector('.outils').onclick = e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.y) y = b.dataset.y; else f = b.dataset.f; n = 30; b.parentNode.querySelectorAll('button').forEach(x => x.classList.toggle('ici', x === b)); liste(); };
  $('#plus').onclick = () => { n += 60; liste(); };
}

/* ---------- parlements ---------- */
async function parliaments(code) {
  const [PA, LA] = await Promise.all([lire('parlements.json'), lire('lu_parlements.json')]), an = Object.values(PA).flatMap(x => Object.keys(x.mois)).sort().pop().slice(0, 4);
  const tot = c => Object.entries((PA[c] || {mois: {}}).mois).reduce((z, [m, n]) => z + (m.startsWith(an) ? n : 0), 0);
  const vifs = Object.keys(PA).filter(c => S.chambres[c]).sort((a, b) => tot(b) - tot(a)), morts = Object.keys(S.chambres).filter(c => !PA[c]); if (!S.chambres[code]) code = '';
  const bt = (c, n) => `<li><button data-c="${c}" class="${c === code ? 'ici' : ''}"><span>${c ? h(nom(S.chambres[c].i)) : T.allch}${c && c !== 'eu' ? `<small>${h(typo(S.chambres[c][L]))}</small>` : ''}</span><b>${n}</b></button></li>`;
  let X; const P = PA[code];
  if (!code) X = vifs.flatMap(c => PA[c].i.map(e => [e, c])).sort((a, b) => b[0].d.localeCompare(a[0].d));
  else if (P) X = (await lire(`parlements/${code}.json`)).i.map(e => [e, code]);
  const mois = P && [...Array(12)].map((_, k) => P.mois[`${an}-${String(k + 1).padStart(2, '0')}`] || 0), mm = P && Math.max(...mois, 1), nm = k => new Date(Date.UTC(2026, k, 15)).toLocaleDateString(LOC, {month: 'long', timeZone: 'UTC'});
  V.innerHTML = `${tete('parliaments')}<div class="lat"><section class="carte colle"><h2>${T.in(an)}</h2><ul class="menu long">${bt('', nb(vifs.reduce((z, c) => z + tot(c), 0)))}${vifs.map(c => bt(c, nb(tot(c)))).join('')}${morts.map(c => bt(c, '')).join('')}</ul></section>
  <section class="carte"><h2>${code ? `${h(nom(S.chambres[code].i))}${code !== 'eu' ? `, ${h(typo(S.chambres[code][L]))}` : ''}` : T.allch}</h2>${P ? `<p class="note" style="margin:.1rem 0 0">${T.bymonth(an)}</p><div class="col" style="height:6rem">${mois.map((n, k) => `<i style="height:${100 * n / mm}%" data-b="${maj(nm(k))}${FR ? '\u00a0:' : ':'} ${n}"></i>`).join('')}</div><div class="axe" style="margin-bottom:1rem"><span>${maj(nm(0))}</span><span>${maj(nm(11))}</span></div>${P.panne ? `<p class="note">${T.stopped(jour(P.panne))}</p>` : ''}` : ''}${X ? `<ul class="liste" style="margin-top:.7rem">${X.map(([e, c]) => parlLi(e, c, LA)).join('')}</ul>` : `<p class="defaut"><b>${T.nolive}.</b> ${T.nolive_t(code)}</p>`}</section></div>${source(T.s_pa(Object.keys(PA).length), Object.values(PA).map(x => x.lu).filter(Boolean).sort().pop())}<p class="note">${T.ia}</p>`;
  V.querySelector('.menu').onclick = e => { const b = e.target.closest('[data-c]'); if (b) location.hash = 'parliaments' + (b.dataset.c ? '/' + b.dataset.c : ''); };
}

/* ---------- presse ---------- */
async function press(x) {
  const [PR, LP] = await Promise.all([lire('presse.json'), lire('lu_presse.json')]), P = PR.titres.filter(e => (LP[e.id] || [0, 0, 0, 1])[3]); let p = '', k = 0, q = '', n = 40;
  if (/^\d+$/.test(x || '')) k = +x; else if (S.presse[x]) p = x;
  const de = P[P.length - 1].d;
  V.innerHTML = `${tete('press')}<div class="lat"><div class="colle"><section class="carte"><h2>${T.countries}</h2><p class="note" style="margin:.1rem 0 0">${T.since(court(de))}</p><ul class="menu long" id="mp" style="max-height:19rem"></ul></section><section class="carte" style="margin-top:1rem"><h2>${T.claims}</h2><p class="note" style="margin:.1rem 0 0">${T.claims_n}</p><ul class="menu long" id="mk" style="max-height:19rem"></ul></section></div>
  <section class="carte"><div class="outils"><input type="search" id="q" placeholder="${FR ? 'Chercher dans les titres' : 'Search the headlines'}" aria-label="${FR ? 'Chercher dans les titres' : 'Search the headlines'}"></div><ul class="liste" id="li"></ul><p style="text-align:center;margin:.6rem 0 0"><button class="bouton" id="plus">${T.more}</button></p></section></div>${source(T.s_pr(PR.lisibles), PR.lu)}<p class="note">${T.ia}</p>`;
  const $ = z => V.querySelector(z), dansP = e => !p || e.p === p, dansK = e => !k || (LP[e.id] || [])[2] === k, compte = (X, f) => { const C = {}; X.forEach(e => { const c = f(e); if (c) C[c] = (C[c] || 0) + 1; }); return Object.entries(C).sort((a, b) => b[1] - a[1]); };
  const dessine = () => { const m = q.toLowerCase().split(/\s+/).filter(Boolean), X = P.filter(e => dansP(e) && dansK(e) && m.every(w => (e.t + ' ' + titreDe(e, LP) + ' ' + e.n).toLowerCase().includes(w)));
    const cp = compte(P.filter(dansK), e => e.p), ck = compte(P.filter(dansP), e => (LP[e.id] || [])[2]);
    $('#mp').innerHTML = `<li><button data-p="" class="${p ? '' : 'ici'}"><span>${T.allp}</span><b>${nb(P.filter(dansK).length)}</b></button></li>` + cp.map(([c, z]) => `<li><button data-p="${c}" class="${c === p ? 'ici' : ''}"><span>${h(nom(S.presse[c]))}</span><b>${z}</b></button></li>`).join('');
    $('#mk').innerHTML = (k ? `<li><button data-k="0"><span>${T.all === 'All' ? 'All headlines' : 'Tous les titres'}</span><b>${nb(P.filter(dansP).length)}</b></button></li>` : '') + ck.filter(([c]) => N[c]).map(([c, z]) => `<li><button data-k="${c}" class="${+c === k ? 'ici' : ''}"><span>${cit(N[c][L])}</span><b>${z}</b></button></li>`).join('');
    $('#li').innerHTML = X.slice(0, n).map(e => presseLi(e, LP)).join('') || `<li class="defaut">${T.none}</li>`; $('#plus').hidden = X.length <= n; };
  dessine();
  $('#q').oninput = e => { q = e.target.value; n = 40; dessine(); };
  $('#plus').onclick = () => { n += 60; dessine(); };
  $('#mp').onclick = e => { const b = e.target.closest('[data-p]'); if (b) { p = b.dataset.p; n = 40; dessine(); } };
  $('#mk').onclick = e => { const b = e.target.closest('[data-k]'); if (b) { k = +b.dataset.k === k ? 0 : +b.dataset.k; n = 40; dessine(); } };
  $('#li').onclick = e => { const b = e.target.closest('[data-narratif]'); if (b) { k = +b.dataset.narratif; n = 40; dessine(); scrollTo(0, 0); } };
}

/* ---------- États ---------- */
const chercheEtat = () => `<div class="outils" style="max-width:26rem"><input type="search" id="etat" list="tous" placeholder="${T.find}" aria-label="${T.find}"><datalist id="tous">${S.etats.map(e => e[L]).sort((a, b) => a.localeCompare(b, L)).map(x => `<option value="${h(x)}">`).join('')}</datalist></div>`;
const brancheEtat = () => { const i = V.querySelector('#etat'), va = () => { const x = i.value.trim().toLowerCase(), e = S.etats.find(e => e[L].toLowerCase() === x); if (e) location.hash = 'states/' + e.i; }; i.oninput = va; i.onkeydown = ev => { if (ev.key === 'Enter') { const x = i.value.trim().toLowerCase(), e = x && S.etats.find(e => e[L].toLowerCase().startsWith(x)); if (e) location.hash = 'states/' + e.i; } }; };
async function states(x) {
  if (E[x]) return etat(x);
  let q = S.questions[x] ? x : 'cs_reforme';
  V.innerHTML = `${tete('states')}${chercheEtat()}<div class="lat ample"><section class="carte"><h2>${T.demands}</h2><div id="mq" style="max-height:66vh;overflow:auto;margin:0 -.7rem;padding:0 .7rem">${S.themes.map(z => `<p class="note" style="margin:.9rem 0 0">${h(z[L])}</p><ul class="menu" style="margin-top:.1rem">${z.q.concat().sort((a, b) => S.questions[b].e.length - S.questions[a].e.length).map(k => `<li><button data-q="${k}"><span>${h(S.questions[k][L])}</span><b>${S.questions[k].e.length}</b></button></li>`).join('')}</ul>`).join('')}</div></section>
  <section class="carte colle"><h2 id="tq"></h2><p class="note" id="nq" style="margin:.1rem 0 .6rem"></p><div class="hemi" id="hq">${salle(() => 'off')}<b class="coeur" id="cq"></b></div>${leg([['cm', T.maj], ['cu', T.eur], ['ca', T.aut]])}<p class="noms" id="lq"></p></section></div>${source(T.s_st)}`;
  const $ = z => V.querySelector(z), voir = k => { q = k; const Z = S.questions[k], s = new Set(Z.e); $('#tq').textContent = Z[L]; $('#cq').textContent = Z.e.length; $('#nq').textContent = `${Z.e.length} ${T.stated}`;
    const G = {m: 0, u: 0, a: 0}; Z.e.forEach(i => G[E[i].g]++); $('#nq').textContent = FR ? `${G.m} États sur 134 dans la majorité de vote, ${G.u} sur 48 en Europe et chez ses alliés, 2024-2026` : `${G.m} of 134 states in the voting majority, ${G.u} of 48 in Europe and among its allies, 2024-2026`;
    $('#lq').innerHTML = Z.e.map(i => E[i]).sort((a, b) => a[L].localeCompare(b[L], L)).map(e => `<button data-etat="${e.i}">${h(e[L])}</button>`).join(', '); V.querySelectorAll('#hq circle').forEach((c, j) => c.setAttribute('class', s.has(S.etats[j].i) ? S.etats[j].g : 'off')); V.querySelectorAll('[data-q]').forEach(b => b.classList.toggle('ici', b.dataset.q === k)); };
  voir(q); brancheEtat();
  $('#mq').onclick = e => { const b = e.target.closest('[data-q]'); if (b) { voir(b.dataset.q); history.replaceState(null, '', '#states/' + b.dataset.q); if (innerWidth < 861) $('#hq').scrollIntoView({block: 'center'}); } };
}
async function etat(i) {
  const [X, VO, CO, PR, LP, PA, LA] = await Promise.all([`etats/${i}`, 'votes', 'contributions', 'presse', 'lu_presse', 'parlements', 'lu_parlements'].map(f => lire(f + '.json'))), e = E[i], k = S.etats.indexOf(e);
  const anp = Object.keys(CO.annees).sort().pop(), c = CO.annees[anp][i], p = Object.keys(S.presse).find(a => S.presse[a] === i), ch = Object.keys(S.chambres).find(a => S.chambres[a].i === i);
  const ptit = p ? PR.titres.filter(z => z.p === p && (LP[z.id] || [0, 0, 0, 1])[3]).slice(0, 4) : [], pch = ch && PA[ch] ? PA[ch].i : [], W = VO.r.filter(r => r.v[k] !== '-').slice(0, 9), M = {Y: T.yes, N: T.no, A: T.abs, X: T.out};
  const rang = Z => Z.map(([j, n]) => `<button data-etat="${j}">${h(nom(j))}</button> ${pc(n)}`).join(', ');
  const th = S.themes.map(z => [z, z.q.filter(q => X.pos[q])]).filter(z => z[1].length);
  V.innerHTML = `<p style="margin:0 0 .5rem"><a href="#states">${T.back}</a></p><h1>${h(e[L])}</h1><p class="chapo"><i class="pastille ${e.g}"></i>${t(T.grp[e.g])}. ${t(c ? T.contrib(anp, court(c[0]), nb(c[1])) : T.nocontrib(anp, court(CO.lu)))}.</p>${chercheEtat()}
  <div class="g2"><section class="carte"><h2>${T.said}</h2><p class="note" style="margin:.1rem 0 .4rem">${T.said_n}</p>${th.map(([z, Q]) => `<p class="note" style="margin:1rem 0 .2rem">${h(z[L])}</p>${Q.map(q => { const o = X.pos[q], u = o[L] || o.en; return `<div class="pos"><b style="font-weight:600">${h(S.questions[q][L])}</b> <span class="an">${o.a.join(', ')}</span>${u ? `<p>${cit(debut(u.replace(/^[“"«]\s*|\s*[”"»]$/g, '')))}</p>` : ''}</div>`; }).join('')}`).join('') || `<p class="defaut">${T.nosaid}</p>`}</section>
  <div><section class="carte"><h2>${T.agree}</h2><p class="note" style="margin:.1rem 0 .7rem">${T.agree_n(jour(VO.jusqu_au))}</p>${barres(['CHN', 'RUS', 'FRA', 'USA'].filter(z => X.poles[z] != null).map(z => [h(nom(z)), X.poles[z], 100, pc(X.poles[z]), 0]))}<p class="noms"><b>${T.close}${FR ? '\u00a0:' : ':'}</b> ${rang(X.pres)}</p><p class="noms" style="margin-top:.35rem"><b>${T.far}${FR ? '\u00a0:' : ':'}</b> ${rang(X.loin)}</p></section>
  <section class="carte" style="margin-top:1rem"><h2>${T.lastvotes}</h2><table class="table" style="margin-top:.4rem"><tbody>${W.map(r => `<tr><td style="white-space:nowrap"><i class="pastille ${r.v[k]}"></i>${M[r.v[k]]}</td><td>${lien(doc(r.n), t(titre(r)))}<br><span class="note">${court(r.d)}, ${r.t[0]} ${T.y1}, ${r.t[1]} ${T.n1}, ${r.t[2]} ${T.a1(r.t[2])}</span></td></tr>`).join('')}</tbody></table></section>
  ${ptit.length ? `<section class="carte" style="margin-top:1rem"><h2>${T.itspress}</h2><ul class="liste" style="margin-top:.5rem">${ptit.map(z => presseLi(z, LP, 0)).join('')}</ul><p style="margin:.6rem 0 0"><a href="#press/${p}">${T.seeall}</a></p></section>` : ''}
  ${pch.length ? `<section class="carte" style="margin-top:1rem"><h2>${T.itsparl}</h2><ul class="liste" style="margin-top:.5rem">${pch.slice(0, 2).map(z => parlLi(z, ch, LA)).join('')}</ul><p style="margin:.6rem 0 0"><a href="#parliaments/${ch}">${T.seeall}</a></p></section>` : ''}</div></div>${source(T.s_st, null)}`;
  brancheEtat();
}

/* ---------- navigation ---------- */
const VUES = {now, assembly, council, parliaments, press, states};
let jeton = 0;
async function route(calme) {
  const [v0, x] = location.hash.slice(1).split('/'), v = VUES[v0] ? v0 : 'now', j = ++jeton;
  clearInterval(film); film = 0; bulle.style.opacity = 0;
  document.querySelectorAll('#rubriques a').forEach(a => { const o = a.dataset.v === v; a.classList.toggle('ici', o); o ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); if (o && innerWidth < 861) a.scrollIntoView({inline: 'center', block: 'nearest'}); });
  if (!calme) scrollTo(0, 0);
  try {
    if (!S) { V.innerHTML = `<p class="defaut">${T.load}</p>`; S = await lire('socle.json'); E = Object.fromEntries(S.etats.map(e => [e.i, e])); N = Object.fromEntries(S.narratifs.map(n => [n.k, n])); }
    if (j === jeton) await VUES[v](x && decodeURIComponent(x));
  } catch (e) { console.error(e); if (j === jeton) V.innerHTML = `<p class="defaut">${T.fail}</p>`; }
}
const bulle = document.body.appendChild(Object.assign(document.createElement('div'), {id: 'bulle'}));
document.addEventListener('pointerover', e => { const d = e.target.dataset || {}, x = d.i ? E[d.i][L] : d.b; if (!x) { bulle.style.opacity = 0; return; } const c = e.target.getAttribute('class') || '', m = {Y: T.yes, N: T.no, A: T.abs, X: T.out}[c.split(' ')[0]]; const r = e.target.getBoundingClientRect(); bulle.textContent = x + (m ? `${FR ? '\u00a0:' : ':'} ${m.toLowerCase()}` : ''); const w = bulle.offsetWidth / 2 + 8; bulle.style.left = Math.min(innerWidth - w, Math.max(w, r.left + r.width / 2)) + 'px'; bulle.style.top = r.top + 'px'; bulle.style.opacity = 1; });
V.addEventListener('click', e => { const c = e.target.closest('circle[data-i]'), b = e.target.closest('[data-etat]'); if (c) location.hash = 'states/' + c.dataset.i; else if (b) location.hash = 'states/' + b.dataset.etat; });
addEventListener('hashchange', () => route());
document.getElementById('rubriques').innerHTML = Object.keys(VUES).map(v => `<a href="#${v}" data-v="${v}">${T[v]}</a>`).join('');
document.getElementById('indep').textContent = T.indep;
// la page reste à jour quand on la laisse ouverte
setInterval(() => { if (document.hidden || film || document.activeElement?.matches('input,select') || !/^#?(now)?$/.test(location.hash)) return; Object.keys(memo).forEach(f => { if (!/^(socle|votes|etats)/.test(f)) delete memo[f]; }); route(true); }, 6e5);
route();
})();
