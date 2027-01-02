// Every word that he reads. Another language is another file like this one.

const hour = date => date.toLocaleTimeString('it', { hour: '2-digit', minute: '2-digit' });
const one = (n, single, many) => `${number(n)} ${n === 1 ? single : many}`;
const number = (x, digits = 0) => x.toLocaleString('it', { minimumFractionDigits: digits, maximumFractionDigits: digits });
const degrees = x => (Math.abs(x) < 10 ? number(x, 1) : number(x)) + '°';
const wide = x => x >= 60 ? `${(x / 60).toLocaleString('it', { maximumFractionDigits: 1 })}°` : x >= 1 ? `${x.toLocaleString('it', { maximumFractionDigits: x < 10 ? 1 : 0 })}′` : `${number(x * 60)}″`;  // from minutes of arc
const thousands = x => x >= 1e9 ? `${number(x / 1e9, 1)} miliardi di` : x >= 1e6 ? `${(x / 1e6).toLocaleString('it', { maximumSignificantDigits: 2 })} milioni di` : number(x);
const minutes = x => `${number(Math.abs(x), Math.abs(x) < 10 ? 1 : 0)}′`;
const WINDS = ['nord', 'nord-est', 'est', 'sud-est', 'sud', 'sud-ovest', 'ovest', 'nord-ovest'];
const wind = azimuth => WINDS[Math.round(azimuth / 45) % 8];

const TAKEN = { light: 'Foto', dark: 'Dark', flat: 'Flat' };
const shutter = x => x < 0.3 ? `1/${number(1 / x)} s` : `${number(x, x % 1 ? 1 : 0)} s`;

// How long something lasts, to the minute.
function lasts(seconds) {
  const m = Math.ceil(seconds / 60);
  if (seconds < 90) return `${number(Math.ceil(seconds))} secondi`;
  return m < 60 ? one(m, 'minuto', 'minuti') : one(Math.floor(m / 60), 'ora', 'ore') + (m % 60 ? ` e ${one(m % 60, 'minuto', 'minuti')}` : '');
}

function span(seconds) {
  const s = Math.abs(seconds);
  if (s < 90) return one(Math.round(s), 'secondo', 'secondi');
  if (s < 5400) return one(Math.round(s / 60), 'minuto', 'minuti');
  if (s < 129600) return one(Math.round(s / 3600), 'ora', 'ore');
  return one(Math.round(s / 86400), 'giorno', 'giorni');
}

// Hours or degrees as an atlas writes them, to the second or, for a title, to the minute.
const sixty = (x, [whole, minute, second], brief) => {
  const n = Math.round(Math.abs(x) * (brief ? 60 : 3600)), two = v => String(v).padStart(2, '0');
  return brief ? `${two(Math.floor(n / 60))}${whole} ${two(n % 60)}${minute}`
    : `${two(Math.floor(n / 3600))}${whole} ${two(Math.floor(n / 60) % 60)}${minute} ${two(n % 60)}${second}`;
};

export const text = {
  search: 'Cerca', menu: 'Menu', close: 'Chiudi', back: 'Indietro', center: 'Telescopio',

  // the line at the top
  silent: 'Nessun contatto', noMount: 'Montatura scollegata', moving: 'Si muove', parking: 'Si parcheggia',
  parked: 'Parcheggiato', tracking: 'Segue le stelle', still: 'Fermo',

  // the card
  looking: 'Cerco il telescopio…',
  lookingText: 'Riprovo da solo.',
  lookingMoving: 'Riprovo da solo. Se si muove ancora, va fermato a mano.',
  connect: 'Collega', connecting: 'Collego…',
  connectText: 'Accendila, poi collegala.',
  chooseText: 'Accendila, poi scegli quale.',
  noneText: 'Il telescopio non ne trova nessuna.',
  where: 'Dove sei?', whereText: 'Serve per sapere che cosa c’è in cielo.',
  hereNow: site => `Sei ancora qui? ${text.siteIs(site)}`,
  gps: 'Usa il GPS', gpsWait: 'Aspetto il GPS…', type: 'Scrivi',
  start: 'Che cosa guardiamo?', startText: 'Tocca il cielo, o cerca un nome.',
  go: 'Vai', asking: 'Chiedo…',
  towards: 'In viaggio verso', towardsPark: 'il parcheggio', left: 'mancano',
  // when the keeper will stop it
  until: { low: (date, lowest) => `Sotto i ${number(lowest)}° alle ${hour(date)}.`, touches: date => `Alle ${hour(date)} il tubo toccherebbe: lì si ferma.` },
  sunUp: 'C’è il Sole: tieni il tappo finché non è arrivato.',
  on: 'Puntato su', onText: 'Lo segue.', offText: 'Fermo: non lo segue più.',
  stoppedShort: left => `Fermo a ${degrees(left)} da`,
  somewhere: 'un punto senza nome',
  height: ({ altitude, azimuth }, rising) => altitude > 0
    ? `Alto ${number(altitude)}° a ${wind(azimuth)}, ${rising ? 'sale' : 'scende'}`
    : `Sotto l’orizzonte${rising ? ', sale' : ''}`,
  coords: ({ ra, dec }, brief) => `${brief ? '' : 'AR '}${sixty(ra, ['h', 'm', 's'], brief).replace(/^24/, '00')}, ${brief ? '' : 'dec '}${dec < 0 ? '−' : '+'}${sixty(dec, ['°', '′', '″'], brief)}`,
  aim: ({ altitude, azimuth }) => `${number(altitude)}° a ${wind(azimuth)}`,
  short: altitude => altitude > 0 ? `${number(altitude)}°` : 'sotto',
  // how much of the sky he sees, from side to side; and where, when that is not where the telescope looks
  view: ({ width, at }, away) => [away && 'Camera non collegata', `Campo ${wide(width)}`, at && `Centro ${text.coords(at, true)}`].filter(Boolean).join('\n'),
  size: minutes => minutes >= 60 ? `largo ${(minutes / 60).toLocaleString('it', { maximumFractionDigits: 1 })}°` : `largo ${number(minutes)}′`,

  refused: {
    target: () => 'Non so dov’è: non ci vado.',
    site: () => 'Prima dimmi dove sei.',
    sun: ({ distance, way }) => way ? `Per arrivarci, girando, il telescopio passerebbe troppo vicino al Sole: a ${degrees(distance)}.` : distance < 0.3 ? 'Il Sole mai: brucia occhi e telescopio.' : `Non ci vado: è a ${degrees(distance)} dal Sole.`,
    low: ({ altitude, lowest, way }) => way ? `Per arrivarci, girando, il telescopio punterebbe più in basso di ${number(lowest)}°, il limite che hai messo.` : altitude < 0
      ? 'Non ci vado: è sotto l’orizzonte.'
      : `Non ci vado: è alto ${number(Math.floor(altitude))}°, il minimo è ${number(lowest)}°.`,
    touches: ({ limit }) => `Non ci vado: il tubo toccherebbe. Da quella parte l’AR arriva fino a ${number(Math.abs(limit))}° da casa.`,
    // a way that is refused has another one
    via: name => `Vai prima su ${name}: così lo evita.`, noVia: 'Prima portalo tu più in alto, con le frecce.',
    lost: () => 'Non sa dove guarda: da solo non va da nessuna parte.',
    mount: () => text.noMount, moves: () => 'Si muove ancora. Aspetta.', follows: () => 'Segue il cielo: prima fermalo, in «Sposta».', blind: () => 'Il telescopio non è ancora pronto. Riprova.',
    other: () => 'Non è partito: comanda un altro telefono.', stopped: () => 'Non è partito: nel frattempo qualcuno ha premuto STOP.',
    unknown: () => 'Il telescopio non accetta questo ordine.',
    parked: () => 'È parcheggiato: prima toglilo dal parcheggio.', busy: () => 'Prima ferma guida e foto.', pole: () => `${text.move.pole}.`,
    side: () => 'La montatura non dice da che parte sta il tubo: con i segni di dove tocca, così non si muove.',
    settling: () => 'Un momento: la montatura riprende quello che hai scelto. Riprova.', settings: () => text.keeper.broken,
  },

  // the program on the telescope that looks where it goes
  keeper: {
    other: 'Comanda un altro telefono', take: 'Comanda tu',
    none: 'Chi sorveglia il telescopio non risponde: fra pochi secondi si ferma tutto, da solo. Finché non torna, da qui c’è solo lo STOP.',
    broken: 'I segni di dove tocca non si leggono più: niente si muove. In fondo a «Sposta» puoi ricominciare senza.',
    unsaved: 'Il telescopio non riesce a scrivere quello che scegli: quando si riaccende lo avrà dimenticato, segni compresi.',
    // the keeper or INDIGO was not there
    fell: ({ who, from, to, times, stopped, stands }) => [`${who === 'keeper' ? 'Chi sorveglia il telescopio' : 'INDIGO, che muove il telescopio,'} ${times > 1 ? `è caduto ${times} volte, dalle ${hour(new Date(from))} alle ${hour(new Date(to))}` : `è caduto alle ${hour(new Date(from))}, per ${span((to - from) / 1000)}`}.`,
      stopped ? `Fermati: ${stopped.split(' ').map(w => ({ go: 'il movimento', park: 'il parcheggio', hand: 'la freccia', follow: 'l’inseguimento', guide: 'la guida', pictures: 'le foto' })[w]).join(', ')}.` : 'Niente si è fermato.',
      who === 'indigo' && stopped && !stands && 'Non so se la montatura si è fermata: guardala.'].filter(Boolean).join(' '),
    read: 'Ho letto',
    // why it stands still, though nobody has stopped it
    stopped: ({ why, what, lowest }) => why === 'unwatched' ? 'Si è fermato: per un momento nessuno lo sorvegliava.'
      : what === 'park' ? why === 'low' ? `Fermo a metà strada: verso il parcheggio scende sotto i ${number(lowest)}°. Abbassa l’altezza minima, in «Menu», e parcheggialo di nuovo. O portalo tu, con le frecce.`
        : why === 'touches' ? 'Fermo a metà strada: verso il parcheggio il tubo toccherebbe. Portalo tu, con le frecce.'
        : 'Fermo a metà strada: verso il parcheggio passa troppo vicino al Sole. Portalo tu, con le frecce, girando largo.'
      : why === 'touches' ? what === 'follow' ? 'Non segue più il cielo: ancora un po’ e il tubo toccava.' : 'Si è fermato: ancora un po’ e il tubo toccava.'
      : why === 'low' ? what === 'follow' ? `È sceso a ${number(lowest)}°, il minimo: non segue più.` : `Si è fermato: stava per scendere sotto i ${number(lowest)}°.`
      : 'Si è fermato: era troppo vicino al Sole.',
  },

  // what is worth looking at tonight
  best: {
    open: 'Il meglio di stanotte', title: 'Il meglio di stanotte',
    light: 'Qui in questa stagione non fa mai buio.',
    night: ({ from, to, deep, rises, sets, steps }) => {
      const lit = Math.round(steps[Math.floor(steps.length / 2)].moon.lit * 100), up = steps[0].moon.altitude > 0;
      return `${deep ? 'Buio' : 'Quasi buio'} dalle ${hour(from)} alle ${hour(to)}. ` + (rises ? `La Luna (${lit}%) sorge alle ${hour(rises)}.` : sets ? `La Luna (${lit}%) tramonta alle ${hour(sets)}.` : up ? `La Luna (${lit}%) c’è tutta la notte.` : 'Senza Luna.');
    },
    with: ({ camera, away, title }) => away ? `Solo inquadratura: ${title}, non collegata` : camera ? `Foto con ${title}` : `A occhio: ${title}`, noGear: 'A occhio. Con che cosa guardi?',
    now: 'Adesso', first: 'Appena è buio', later: 'Più tardi',
    until: date => `fino alle ${hour(date)}`, at: date => `alle ${hour(date)}`,
  },
  object: {
    open: 'Foto e dati', sky: 'Nel cielo', moon: 'Luna',
    best: 'Al massimo', bestAt: ({ date, altitude, azimuth }) => `${hour(date)}, ${number(altitude)}° a ${wind(azimuth)}`, never: 'Stanotte no: resta basso',
    good: 'Si vede bene', between: ({ from, to }) => `${hour(from)} – ${hour(to)}`,
    size: 'Largo', sizeIs: (size, small) => wide(size) + (small && small < size * 0.95 ? ` × ${wide(small)}` : '') + (size >= 45 ? ` (${number(size / 31)} Lune)` : ''),
    pair: 'Le due stelle', pairIs: ([apart, one, two]) => `a ${number(apart, apart < 10 ? 1 : 0)}″, ${number(one, 1)} e ${number(two, 1)}`,
    far: 'Lontano', farIs: years => `${thousands(years)} anni luce`, awayIs: au => `${thousands(Number((au * 149597870.7).toPrecision(3)))} km`,
    light: 'Magnitudine', lightIs: mag => number(mag, 1),
    moonIs: (away, { altitude }) => altitude > 0 ? `a ${number(away)}°` : 'non c’è',
    lit: 'Illuminata', litIs: part => `${number(part * 100)}%`,
    by: ({ author, licence }) => `Foto di ${author}, ${licence}`,
    survey: 'Come lo vede una lastra del cielo', frame: ({ camera, turn }) => !camera ? 'Quello che entra nell’oculare' : turn === undefined ? 'Quello che entra nella foto, col lato lungo a est-ovest' : 'Quello che entra nella foto, con la camera girata com’era nell’ultima',
  },
  constellations: {
    And: 'Andromeda', Ant: 'Macchina Pneumatica', Aps: 'Uccello del Paradiso', Aql: 'Aquila', Aqr: 'Acquario', Ara: 'Altare', Ari: 'Ariete',
    Aur: 'Auriga', Boo: 'Boote', CMa: 'Cane Maggiore', CMi: 'Cane Minore', CVn: 'Cani da Caccia', Cae: 'Bulino', Cam: 'Giraffa',
    Cap: 'Capricorno', Car: 'Carena', Cas: 'Cassiopea', Cen: 'Centauro', Cep: 'Cefeo', Cet: 'Balena', Cha: 'Camaleonte',
    Cir: 'Compasso', Cnc: 'Cancro', Col: 'Colomba', Com: 'Chioma di Berenice', CrA: 'Corona Australe', CrB: 'Corona Boreale', Crt: 'Cratere',
    Cru: 'Croce del Sud', Crv: 'Corvo', Cyg: 'Cigno', Del: 'Delfino', Dor: 'Dorado', Dra: 'Dragone', Equ: 'Cavallino',
    Eri: 'Eridano', For: 'Fornace', Gem: 'Gemelli', Gru: 'Gru', Her: 'Ercole', Hor: 'Orologio', Hya: 'Idra',
    Hyi: 'Idra Maschio', Ind: 'Indiano', LMi: 'Leone Minore', Lac: 'Lucertola', Leo: 'Leone', Lep: 'Lepre', Lib: 'Bilancia',
    Lup: 'Lupo', Lyn: 'Lince', Lyr: 'Lira', Men: 'Mensa', Mic: 'Microscopio', Mon: 'Unicorno', Mus: 'Mosca',
    Nor: 'Regolo', Oct: 'Ottante', Oph: 'Ofiuco', Ori: 'Orione', Pav: 'Pavone', Peg: 'Pegaso', Per: 'Perseo',
    Phe: 'Fenice', Pic: 'Pittore', PsA: 'Pesce Australe', Psc: 'Pesci', Pup: 'Poppa', Pyx: 'Bussola', Ret: 'Reticolo',
    Scl: 'Scultore', Sco: 'Scorpione', Sct: 'Scudo', Ser: 'Serpente', Sex: 'Sestante', Sge: 'Freccia', Sgr: 'Sagittario',
    Tau: 'Toro', Tel: 'Telescopio', TrA: 'Triangolo Australe', Tri: 'Triangolo', Tuc: 'Tucano', UMa: 'Orsa Maggiore', UMi: 'Orsa Minore',
    Vel: 'Vele', Vir: 'Vergine', Vol: 'Pesce Volante', Vul: 'Volpetta',
  },

  // the equipment
  gear: {
    open: 'Attrezzatura', now: 'Adesso', nothing: 'Senza un setup non so quanto cielo vedi.', setups: 'Setup', compose: 'Componi un setup',
    kinds: { tubes: 'Telescopi', eyepieces: 'Oculari', lenses: 'Barlow e riduttori', cameras: 'Camere' },
    add: { tubes: '+ telescopio', eyepieces: '+ oculare', lenses: '+ barlow' },
    cameras: 'Quando ne colleghi una, si scrive da sola.',
    fields: {
      aperture: ['Diametro', 'mm'], focal: ['Focale', 'mm'], field: ['Campo apparente', '°'], stop: ['Diaframma di campo', 'mm', 'se lo sai: è più preciso del campo apparente'],
      factor: ['Fattore', '×', 'una barlow più di 1, un riduttore meno'], width: ['Larga', 'punti'], height: ['Alta', 'punti'], pixel: ['Un punto', 'µm'],
    },
    short: {
      tubes: ({ aperture, focal }) => [aperture && number(aperture), focal && number(focal)].filter(Boolean).join('/'),
      eyepieces: ({ focal, field }) => [focal && `${focal.toLocaleString('it')} mm`, field && `${number(field)}°`].filter(Boolean).join(' '),
      lenses: ({ factor }) => factor ? `${factor.toLocaleString('it')}×` : '', cameras: () => '',
    },
    sees: ({ camera, round, width, height, scale, power, pupil }) => round ? `${number(power)} ingrandimenti, campo ${wide(width)}, pupilla ${number(pupil, 1)} mm` : `Campo ${wide(width)} × ${wide(height)}, ${number(scale, 1)}″ per punto`,
    name: 'Nome', done: 'Fatto', empty: 'Setup nuovo', without: 'Senza', behind: 'Che cosa c’è dietro', none: 'Prima aggiungine uno.',
    remove: 'Elimina', removeNo: 'No, tienilo', removeYes: setups => 'Sì, elimina' + (!setups ? '' : setups === 1 ? ': un setup resterà senza' : `: ${number(setups)} setup resteranno senza`),
    missing: 'Manca ancora qualcosa.', use: 'Usa questo',
    noTube: 'Prima scegli un telescopio.', noEye: 'Prima scegli un oculare o una camera.', half: name => `Di «${name}» manca qualche numero: aprilo dall’elenco e scrivilo.`,
    away: name => `${name} non è collegata: nel cielo vedi quanto prenderebbe, ma niente foto. Per farle collegala dalla pagina «Foto».`,
    idle: (name, away) => away ? `È collegata ${name}.` : `${name} è collegata, ma adesso guardi tu.`, take: name => `Usa ${name}`,
    align: 'Allineamento', ONE: 'Una stella', MANY: 'Più stelle', stars: (n, most) => `${one(n, 'stella', 'stelle')} su ${number(most)}`,
    alignText: 'Se cambi, poi devi ridire alla montatura dove guarda.', alignLost: 'Adesso la montatura non sa dove guarda: diglielo quando torni al cielo.', alignFailed: 'La montatura non ha cambiato.',
    sky: 'Il cielo dove osservi', skyText: 'Serve a capire quanto disturba la Luna, e che cosa è troppo debole.',
    skies: [['Città', 18.5], ['Periferia', 20], ['Campagna', 21], ['Montagna', 21.7]],
    failed: 'Il telescopio non l’ha salvata: per ora sta solo su questo telefono.',
  },

  // the guiding
  guide: {
    open: 'Guida',
    off: 'Non guida', still: 'Prima porta il telescopio su qualcosa: deve seguire le stelle.',
    first: 'La prima volta della sera si comincia dal fuoco della camera di guida. Poi impara come si muove la montatura: circa due minuti.',
    ready: 'La montatura la conosce già: comincia subito.',
    start: 'Guida', again: 'Impara di nuovo', end: 'Basta guidare', retry: 'Riprova', other: 'Riparti con un’altra stella',
    sharpen: 'Metti a fuoco', stop: 'Basta',
    looking: 'Aspetto la prima immagine della guida', noStar: 'Nessuna stella', turn: 'Gira piano il fuoco, tutta la corsa.',
    width: x => number(x, x < 10 ? 1 : 0), better: 'Meglio', worse: 'Peggio', best: x => `Il migliore finora: ${number(x, x < 10 ? 1 : 0)}`,
    nowhere: 'Se non compare: togli il tappo, allunga la posa o alza il guadagno.',
    enough: 'Gira finché il numero non scende più, poi guida.', tooWide: 'Gira: il numero deve scendere. Per guidare è ancora troppo larga.',
    searching: 'Cerco una stella', searchingText: 'Se non ne trova: togli il tappo, metti a fuoco, o allunga la posa qui sotto.',
    calibrating: (n, all) => `Imparo: passo ${n} di ${all}`,
    leg: ['Tolgo il gioco agli ingranaggi, nord-sud.', 'Tolgo il gioco agli ingranaggi, est-ovest.', 'Mi muovo a nord e guardo la stella.', 'Torno a sud.', 'Mi muovo a ovest e guardo la stella.', 'Torno a est.'],
    left: seconds => `Mancano circa ${seconds > 75 ? one(Math.round(seconds / 60), 'minuto', 'minuti') : `${number(Math.ceil(seconds / 10) * 10)} secondi`}. Poi guida da solo.`,
    guides: 'Guida', good: 'Guida bene', bad: 'Guida male',
    begins: 'Appena partita.',
    error: (seconds, dots) => `La stella balla di ${number(seconds, 1)}″` + (!dots ? '.' : dots < 1 ? ': meno di un punto della foto.' : `: ${number(dots, 1)} punti della foto, le stelle vengono mosse.`),
    noFocal: 'Scrivi qui sotto la focale del tubo di guida: senza, non so quanto balla la stella.',
    noLog: 'Il telescopio non riesce a scrivere il diario: il grafico non avrà passato.',
    lost: 'Stella persa', lostText: 'Nuvole? Se torna, riprende da solo.',
    failed: 'Non è riuscita',
    why: said => [
      [/does not move|too slow|speed is 0/, 'La stella non si è mossa: il cavo della montatura è collegato? Gli assi sono stretti?'],
      [/[Nn]o (guide )?stars/, 'Non vedo stelle: togli il tappo, metti a fuoco, o allunga la posa qui sotto.'],
      [/pole/, 'Troppo vicino al polo: qui non si può guidare.'],
      [/pulse failed/, 'La montatura non risponde ai comandi della guida.'],
      [/download|image|stream/i, 'La camera di guida non dà immagini. Il cavo?'],
    ].find(([sign]) => said.some(s => sign.test(s)))?.[1],
    broken: 'L’ultima volta non è arrivata in fondo.',
    axis: { ra: 'Est-ovest', dec: 'Nord-sud' },
    key: whole => whole ? 'Tutta la guida. Tocca il grafico per gli ultimi 5 minuti.' : 'Ultimi 5 minuti. Tocca il grafico per vederla tutta.',
    set: { drift: 'Contro la deriva', memory: 'Memoria', strength: 'Forza', exposure: 'Posa', gain: 'Guadagno' },
    setText: {
      drift: 'Toglie lo scarto che resta sempre dalla stessa parte. A 0 è spenta.',
      memory: 'Quante misure guarda per capire se la deriva c’è.',
      strength: 'Quanto corregge ogni volta. Se il grafico va a zig zag, abbassala.',
      exposure: 'Allungala se vede poche stelle.',
      gain: 'Alzalo se le stelle sono deboli.',
    },
    unit: { drift: x => number(x, 2), memory: x => one(x, 'misura', 'misure'), strength: x => `${number(x)}%`, exposure: x => `${number(x, 1)} s`, gain: (x, most) => `${number(x)} di ${number(most)}` },
    alarm: 'Stella persa: la guida aspetta che torni.',
    gone: 'Non guida più: la camera di guida non risponde. Guarda i cavi.',
    stopped: 'Non guida più, e le foto vanno avanti.',
  },

  // a mount that has just been switched on does not know where it looks
  lost: {
    ask: 'Dove guarda?', askText: 'La montatura non lo sa: è così appena accesa, e quando cambi l’allineamento.',
    home: 'Al polo, pesi in basso', star: 'Su una stella', skip: 'Salta',
    findStar: 'Quale stella?', findStarText: 'Tocca nel cielo quella che hai al centro, o cercala.',
    skipped: 'Non sa dove guarda', skippedText: 'Lo muovi tu, con le frecce o col pad. Da solo non può andare da nessuna parte, e non può evitare il Sole: puntalo lì solo col filtro davanti, anche al cercatore.',
    tell: 'Dille dove guarda', failed: 'Non l’ha imparato. Riprova.',
  },
  // telling the mount which star it looks at
  align: {
    open: 'È già qui',
    ask: name => `${name} è al centro?`,
    askText: 'La montatura imparerà da qui dove guarda. Se non è quella stella, da adesso andrà nei posti sbagliati.',
    yes: 'Sì, è al centro', no: 'Non ancora',
    failed: 'Non l’ha imparato: il telescopio non ha accettato l’ordine.',
    pad: name => `✕ (o A): ${name} è al centro.`, learned: name => `Imparato: ${name} è al centro.`,
    which: 'Prima scegli nel cielo la stella che hai al centro', moves: 'Si muove ancora: aspetta',
  },

  // moving by hand
  move: {
    open: 'Sposta', hold: 'Tieni premuta una freccia', north: 'Nord', south: 'Sud', east: 'Est', west: 'Ovest',
    pad: 'Col pad: la levetta muove, più la inclini più va forte. Anche la croce, con L1 che rallenta e R1 che accelera. Cerchio (o B) è lo STOP.',
    noPad: 'Il pad non lo vedo. Collegalo al telefono, poi chiudi del tutto questa pagina e riaprila. Poi premi un tasto: la levetta da sola non lo sveglia.',
    tops: { 6: 'piano', 8: 'media', 9: '600×', 12: 'ultra' }, gotos: 'Questa vale anche per i «Vai».',
    speed: 'Velocità, da pianissimo a tutta', inStars: 'Velocità, in volte quella delle stelle', times: x => `${number(x, x < 10 ? 1 : 0)}×`, now: (n, all) => `Velocità ${n} di ${all}`,
    follow: 'Segue il cielo', yes: 'Sì', no: 'No', byHand: 'Lo muovi tu',
    home: 'È a casa, sulle tacche?', axes: ({ ra, dec }) => `Da casa: AR ${ra === null ? '–' : number(ra, 1) + '°'} · Dec ${number(dec, 1)}°`, parkHere: 'Parcheggia qui',
    arrows: 'Nord e sud seguono', MOTOR: 'La montatura', SKY: 'Il cielo',
    deaf: 'Tocca qui: senza, il telefono non mi dà il pad.',
    last: 'Ultimo movimento',
    ended: ({ by, why, seconds }) => `${number(seconds, 1)} s. ` + ({
      pad: 'Finito perché il pad dice che hai lasciato.', finger: 'Finito perché hai alzato il dito.', STOP: 'Finito con lo STOP.', done: 'Finito da sé, al suo posto.',
      blur: 'Finito perché il telefono guardava altro.', pagehide: 'Finito perché la pagina si è chiusa.', hidden: 'Finito perché la pagina non si vedeva.',
      line: 'Finito perché è mancato il contatto col telescopio.', other: 'Finito perché ora comanda un altro telefono.', no: `Finito perché da lì non poteva muoversi: «${why}».`, mount: 'Finito dal telescopio, non da qui.',
    }[by]),
    parked: 'È parcheggiato: prima toglilo dal parcheggio', busy: 'Prima ferma guida e foto',
    touches: 'Da quella parte tocca', pole: 'Sul polo la montatura non dice dov’è l’AR: prima un po’ a nord o a sud',
    sun: 'Troppo vicino al Sole', low: 'Troppo basso', wayOut: 'Le frecce accese lo portano via da lì.',
  },

  // where the tube or the camera touches
  touch: {
    title: 'Dove tocca', how: 'Portalo con le frecce fin dove il tubo o la camera quasi toccano, e segna: oltre non va più, né con le frecce né coi «Vai». Vale per quello che c’è montato ora: se lo cambi, togli i segni e rifalli.',
    here: 'Qui quasi tocca', mark: ({ ra, dec }) => `AR ${number(ra, 1)}° · Dec ${number(dec, 1)}°`, remove: 'Togli', before: 'Si ferma prima del segno',
    broken: 'I segni che c’erano non si leggono più. Finché non ricominci niente si muove: poi rifalli, prima di muoverlo.', forget: 'Ricomincia senza segni',
  },

  // the axis of the mount to the pole
  pole: {
    open: 'Polo', title: 'L’asse al polo',
    before: 'Pesi in basso, il PoleMaster senza tappo verso il polo.',
    turns: degrees => `La montatura si sposta di 1° in declinazione, poi gira da sola: ${number(degrees)}° da una parte, altrettanti dall’altra, e torna. Guarda i cavi, col dito vicino a STOP.`,
    back: degrees => `Ora è girata di ${number(Math.abs(degrees))}° a ${degrees > 0 ? 'ovest' : 'est'}: prima torna indietro, coi pesi in basso, e da lì conta.`,
    known: when => `So già dov’è l’asse nella camera (${new Date(when).toLocaleDateString('it', { day: 'numeric', month: 'long' })}, ${hour(new Date(when))}): con «Riprendi» non gira niente. Se nel frattempo hai smontato il PoleMaster, «Da capo»:`,
    start: 'Comincia', end: 'Basta', resume: 'Riprendi', again: 'Da capo', go: 'Gira',
    camera: 'Accendo il PoleMaster', look: 'Guardo il cielo', lookText: 'Cerco le stelle attorno al polo.',
    blind: 'Non riconosco le stelle', blindText: 'Nuvole? Il tappo? C’è qualcosa davanti? Continuo a guardare.',
    mute: 'Il PoleMaster non risponde', muteText: n => `${n === 1 ? 'Gli ho chiesto una foto e non l’ha data' : `Gli ho chiesto ${number(n)} foto di fila e non ne ha data nessuna`}. Riprovo: tu non devi fare niente. Se va avanti così, guarda il suo cavo.`,
    late: 'La foto non arriva al telefono', lateText: 'Il PoleMaster l’ha fatta. Il WiFi è debole? Riprovo.',
    ready: 'Vedo le stelle',
    turn: n => n ? `Gira: ${n} di 3` : 'Torna indietro', turnText: 'Se un cavo tira, premi STOP.',
    off: ({ up, right }) => `${text.pole.up(up).toLowerCase()}, ${text.pole.right(right).toLowerCase()}`,
    sofar: off => `Per ora: ${text.pole.off(off)}. Le viti non ancora: finisco il giro.`, was: off => `Se giri le viti, fermati un momento. L’ultima volta che le ho viste: ${text.pole.off(off)}.`,
    up: x => `${x > 0 ? 'Alza' : 'Abbassa'} ${minutes(x)}`, right: x => `Verso ${x > 0 ? 'destra' : 'sinistra'} ${minutes(x)}`,
    left: x => `Manca ${minutes(x)}.`, moves: 'Si muove: aspetta che si fermi.', still: 'È fermo.', side: 'Destra e sinistra guardando il polo. Il cerchio è il polo, la croce è l’asse.',
    found: n => `Riconosciute ${number(n)} stelle.`, few: 'L’asse viene da due foto sole: può sbagliare di 0,5′.',
    good: 'Ci sei', goodText: 'Stringi le viti, e guarda che resti qui.',
    halted: 'Il giro si è interrotto.', none: 'Il PoleMaster non c’è. Il cavo?', south: 'Per ora so farlo solo col polo nord.',
    light: 'Luce del cannocchiale polare', lightText: '0 è spenta. Se la cambi dalla pulsantiera, qui non si vede.',
  },

  // the pictures
  pictures: {
    open: 'Foto',
    many: 'Quante', seconds: 'Secondi l’una', long: seconds => `Dura almeno ${lasts(seconds)}.`,
    // `first`: no other picture is on the page, which could be taken for this one
    fromCamera: first => `${first ? 'La foto' : 'La prossima'} esce dalla camera…`,
    fromThere: (first, got, all) => `Scarico ${first ? 'la foto' : 'la prossima'}${!got ? '…' : `: ${number(got / 1e6, 1)}${got < all ? ` di ${number(all / 1e6, 1)}` : ''} MB`}`,
    lost: 'La foto non è arrivata fin qui.',
    try: 'Prova', start: 'Inizia', end: 'Basta foto', endTrial: 'Lascia stare',
    looking: 'Cerco dove guarda questa foto.',
    farther: (far, known) => `Non guarda entro ${number(far)}° da ${known ? 'dove dice la montatura' : 'sopra la testa'}: cerco più in là. Ma se non è a fuoco, o la focale qui sotto è sbagliata, non lo trovo.`,
    focal: 'Per dire dove guarda mi serve la focale, qui sotto.',
    center: 'Centra', centring: 'Lo porto al centro', learn: 'Impara da qui', learned: 'Ora sa dove guarda.',
    stale: 'Per centrare fanne un’altra: da allora può essersi mosso.',
    beside: (name, far) => `${name}: a ${wide(far * 60)} dal centro della foto.`, there: coords => `La foto guarda ${coords}.`,
    blind: (n, enough, whole) => !enough ? `Non so dire dove guarda: vedo ${n ? one(n, 'stella', 'stelle') : 'solo buio'}. Il tappo? Nuvole? Una posa più lunga?` : whole ? 'Non so dire dove guarda: non riconosco le stelle. A fuoco? La focale qui sotto è giusta?' : 'Non so dire dove guarda. Fai una prova: lo cerco in tutto il cielo.',
    cut: 'Non so dire dove guarda: il telescopio non mi dà le stelle. Riprova.',
    poor: 'Per dire dove guarda mi mancano le stelle deboli: sono il pacchetto stargazer-stars.',
    trial: 'Foto di prova', tried: 'Prova: non resta sul telescopio',
    count: (n, all, kind) => `${TAKEN[kind] || 'Foto'} ${number(n)} di ${number(all)}`,
    rest: seconds => seconds > 0 ? `Questa: ancora ${number(Math.ceil(seconds))} s.` : 'Questa: esce dalla camera.',
    dither: 'Sposta le stelle', yes: 'sì', no: 'no',
    dithering: ({ every, seconds }) => `${every > 1 ? `Ogni ${number(every)} foto` : 'Dopo ogni foto'}, contro i difetti della camera: costa almeno ${lasts(seconds)}.`,
    unguided: 'Tra una foto e l’altra non sposta le stelle: per quello deve guidare.',
    moves: 'Sposto un po’ le stelle.',
    finish: 'Finisci dopo questa', last: 'È l’ultima: poi si ferma.',
    left: seconds => `Mancano ${lasts(seconds)}: finisce alle ${hour(new Date(Date.now() + seconds * 1000))}.`,
    done: (all, kind) => kind === 'dark' ? `Dark finiti: ${number(all)}` : `Foto finite: ${number(all)}`,
    broken: (n, all, kind) => kind === 'dark' ? `Dark interrotti: fatti ${number(n)} di ${number(all)}` : `Foto interrotte: fatte ${number(n)} di ${number(all)}`,
    alarm: 'Le foto si sono fermate. Guarda la camera e il suo cavo.',
    why: said => said.length ? `Dice: «${said[0]}»` : 'Quelle già fatte sono sul telescopio.',
    still: 'Il telescopio non segue le stelle: verranno mosse.',
    dial: 'Gira la ghiera della Canon su B', dialText: 'Su B la posa dura i secondi che scegli qui. Sulle altre decide la Canon.',
    noCard: 'Nella Canon non c’è una scheda, o è piena: ogni foto resta in una copia sola.',
    moved: ({ from, to, dots, dithered }) => `Dalla foto ${from} alla ${to} le stelle si sono spostate` + (dots === null ? ', ma non so di quanto' : dots < 1 ? ' di meno di un punto' : ` di ${one(Math.round(dots), 'punto', 'punti')}`) + (dithered ? ', anche di proposito.' : '.'),
    lose: 'Ci sono foto in corso',
    loseText: (n, all) => `È alla ${number(n)} di ${number(all)}. Se si muove, finiscono qui.`,
    loseGo: 'Vai lo stesso', losePark: 'Parcheggia lo stesso', stay: 'Resta qui',
  },

  // flats, darks, and the order of an evening
  evening: { flats: 'Flat', pictures: 'Foto', darks: 'Dark', now: 'adesso', later: 'poi', missing: 'mancano', runs: 'in corso' },
  flats: {
    many: 'Quanti', end: 'Basta flat', none: 'Stanotte non ci sono ancora flat', have: n => `Flat di stanotte: ${number(n)}`,
    valid: 'Valgono finché la camera resta dov’è. Se la togli, rifalli.',
    how: 'Tablet bianco e poco luminoso, con un foglio bianco davanti, che copra tutto l’obiettivo. Oppure il cielo appena dopo il tramonto, con un panno bianco sul tubo.',
    dial: 'Gira la ghiera della Canon su M', dialText: 'I flat sono pose corte: su M il tempo lo sceglie l’app. Per foto e dark poi torna su B.',
    seeking: 'Cerco la posa giusta', time: seconds => `Posa di ${shutter(seconds)}.`, full: (seconds, level) => `Con ${shutter(seconds)} la foto è piena al ${number(level * 100)}%.`,
    slope: x => `Luce: ${number(x * 100)}% di differenza tra un lato e l’altro.`, stay: 'Lascia aperta questa pagina: li fa lei, uno per uno.',
    uneven: 'La luce non è uguale', unevenText: 'Lo schermo copre tutto l’obiettivo? Spegni le altre luci, o sposta il panno.',
    bright: 'Troppa luce', brightText: 'Serve una posa più corta di 1/200 di secondo, e lì l’otturatore lascia il segno. Abbassa lo schermo, o aspetta che faccia più buio.',
    dark: 'Troppo buio', darkText: 'Non bastano 30 secondi. Alza la luce.',
    failed: 'I flat si sono fermati', failedText: 'Quelli già fatti sono sul telescopio.',
    again: 'Riprova', anyway: 'Falli lo stesso',
  },
  darks: {
    title: 'Dark', end: 'Basta dark', ask: 'I dark per queste foto?', tonight: 'Foto di stanotte', home: 'Dark da fare a casa',
    lot: ({ seconds, iso }) => `${number(seconds, seconds % 1 ? 1 : 0)} s, ISO ${iso}`,
    pictures: g => `${one(g.count, 'foto', 'foto')} da ${text.darks.lot(g)}` + (g.warm === null ? '' : `, sensore a ${g.cold === g.warm ? '' : `${number(g.cold)}–`}${number(g.warm)}°`),
    have: g => g.darks.length ? `Dark: ${text.darks.warmths(g.darks)}.` + (g.far === null ? '' : g.far ? ` Fino a ${number(g.far)}° di differenza.` : ' Stesse temperature.') : 'Dark: nessuno.',
    warmths: lots => lots.map(d => number(d.count) + (d.celsius === null ? '' : ` a ${number(d.celsius)}°`)).join(', '),
    now: 'Adesso', later: 'Dopo, a casa', enough: 'Bastano questi',
    cap: 'Metti il tappo', capText: d => `${number(d.count)} dark da ${text.darks.lot(d)}.`, begin: 'C’è: inizia', leave: 'Lascia stare',
    lit: 'C’era luce: il tappo non c’era', litText: n => n === 1 ? 'L’ultima foto non è un dark.' : `Le ultime ${number(n)} foto non sono dark.`, throw: 'Butta e rifai', keep: 'Tieni lo stesso',
    wish: w => `${number(w.count)} da ${text.darks.lot(w)}` + (w.celsius === null ? '' : `, a ${number(w.celsius)}°`), done: lots => lots.length && `Fatti: ${text.darks.warmths(lots)}.`, remove: 'Togli',
    blind: 'Non riesco a leggere che cosa c’è sul telescopio.', unwritten: 'Il telescopio non ha preso la nota. Riprova.',
  },
  iso: { name: 'ISO', have: 'Con i dark che ho già', none: 'Ancora nessuno.', failed: 'La camera non ha preso gli ISO. Riprova.' },

  // which devices
  device: { guide: 'Camera di guida', pulses: 'Comandi della guida', camera: 'Camera per le foto' },
  focal: { guide: 'Focale del tubo di guida', camera: 'Focale del telescopio' },
  which: { guide: 'Quale camera guida?', pulses: 'Chi muove la montatura?', camera: 'Quale camera fa le foto?' },
  whichText: { guide: 'Accendila, poi sceglila.', pulses: 'Di solito la montatura stessa.', camera: 'Accendila, poi sceglila.' },
  whichNone: 'Il telescopio non ne trova nessuna.',
  change: 'Cambia', unknown: 'non la so ancora',

  // what did not happen
  failed: {
    device: 'Non si è collegata. È accesa? Il cavo?',
    setting: 'Il telescopio non ha preso il numero. Riprova.',
    guide: 'La guida non è partita: il telescopio non ha accettato l’ordine.',
    pictures: 'Le foto non sono partite: il telescopio non ha accettato l’ordine.',
    connect: 'Non si è collegata in 15 secondi. È accesa? Il cavo?',
    go: 'Non è partito: il telescopio non ha accettato l’ordine.',
    busy: 'Non è partito: il telescopio era ancora occupato.',
    park: 'Non si parcheggia: il telescopio non ha accettato l’ordine.',
    unpark: 'È ancora parcheggiato: il telescopio non ha accettato l’ordine.',
    site: 'Il telescopio non ha preso la posizione. Riprova.',
    gps: 'Il GPS non risponde. Riprova, o scrivi la posizione.',
    gpsDenied: 'Safari non dà il GPS a questa pagina. Scrivi la posizione.',
    says: words => `Dice: «${words}»`,
  },

  // the red line that cannot be missed
  alarm: {
    stopSent: 'STOP senza risposta: lo ripeto.',
    stopWaiting: 'STOP parte appena torna il contatto.',
    stopFailed: 'Si muove ancora dopo lo STOP: togli corrente.',
    low: (date, lowest) => `Alle ${hour(date)} arriva a ${number(lowest)}°, e si ferma da solo.`,
    touches: date => `Alle ${hour(date)} il tubo toccherebbe: lì smette di seguire il cielo.`,
    clock: seconds => `L’orologio del telescopio è ${seconds > 0 ? 'avanti' : 'indietro'} di ${span(seconds)}: punterà storto.`,
  },

  // the GPS on a page that is not on https
  safe: {
    why: 'Il telefono dà la posizione solo a una pagina protetta. Questa non lo è, ma c’è la sua gemella.',
    get: 'Una volta sola, su questo telefono: 1. Scarica il profilo del telescopio.', getIt: 'Scarica',
    install: '2. Impostazioni, Generali, VPN e gestione dispositivi: tocca il profilo «Stargazer» e installalo.',
    trust: '3. Impostazioni, Generali, Info, Attendibilità certificati: accendi «Stargazer».',
    then: '4. Da adesso usa sempre la pagina protetta.', go: 'Da adesso usa sempre quella.', open: 'Apri la pagina protetta',
  },

  // switching the machine on the telescope off
  off: {
    name: 'Corrente', before: 'Prima di staccarla, spegni.', open: 'Spegni',
    ask: 'Spengo tutto?', askText: 'Si fermano telescopio, guida e foto.',
    lose: (n, all) => `La foto ${number(n)} di ${number(all)} finisce qui.`,
    place: 'Il telescopio resta puntato dov’è. Se lo vuoi a posto, prima parcheggialo.',
    yes: 'Spegni', stay: 'Annulla',
    going: 'Si spegne', wait: 'Non staccare ancora la corrente.',
    done: 'Spento', doneText: 'Adesso puoi staccare la corrente. Per riaccenderlo, ridagliela.',
    moves: 'Non lo spengo: il telescopio si muove ancora. Premi STOP.',
    failed: 'Non si è spento. Riprova.',
  },

  // the search
  hint: 'M31, Vega, Giove', erase: 'Cancella', capitals: ['Una maiuscola', 'Solo maiuscole', 'Minuscole'], now: 'Adesso in cielo', nothing: 'Non lo conosco.',

  // the other page
  park: 'Parcheggia', unpark: 'Togli dal parcheggio',
  parkSure: { title: 'Lo parcheggio?', text: 'Si muove da solo. Guarda i cavi.', yes: 'Sì, parcheggia', no: 'Resta qui' },
  hereSure: { title: 'Tacche pari, pesi in basso, tubo al polo?', text: 'Da qui la montatura ricomincia a contare, e qui resta parcheggiata. Se non è vero, poi punta tutto storto.', yes: 'Sì, parcheggia qui', no: 'Non ancora' },
  unparkSure: { title: 'È al polo, coi pesi in basso?', text: 'Da lì ricomincia a contare. Se non è vero, poi punta tutto storto.', yes: 'Sì, è al polo', no: 'Lascialo lì' },
  mount: 'Montatura', site: 'Posizione', lowest: 'Altezza minima', clock: 'Orologio', lastStop: 'Ultimo STOP', light: 'Schermo', about: 'Da dove viene',
  siteIs: ({ lat, lon }) => `${number(Math.abs(lat), 2)}° ${lat < 0 ? 'S' : 'N'}, ${number(Math.abs(lon), 2)}° ${lon < 0 ? 'O' : 'E'}`,
  siteNone: 'non ancora data',
  latitude: 'Latitudine', longitude: 'Longitudine', north: 'N', south: 'S', east: 'E', west: 'O', save: 'Salva',
  siteWrong: 'Latitudine fino a 90°, longitudine fino a 180°.',
  took: ([sent, answered]) => `partito in ${number(sent)} ms, ` + (answered === undefined ? 'nessuna risposta' : `risposta in ${number(answered)} ms`),
  clockIs: seconds => seconds === null ? 'non lo so ancora' : Math.abs(seconds) < 2 ? 'uguale al telefono' : `${seconds > 0 ? 'avanti' : 'indietro'} di ${span(seconds)}`,
  night: 'Notte', day: 'Giorno',
  screen: 'Schermo, se non lo tocchi', screenOff: 'Si spegne', screenOn: 'Resta acceso',
  credits: 'Programma libero, AGPL-3.0. Il cielo è di Stellarium Web Engine (AGPL-3.0, github.com/Stellarium/stellarium-web-engine), '
    + 'con modifiche nostre. Stelle deboli: ESA/Gaia/DPAC (CC BY-NC 3.0 IGO); posti di quelle luminose: Hipparcos, ESA. Dati degli oggetti: OpenNGC (CC BY-SA 4.0), Wikidata, Washington Double Star Catalog. Foto: ognuna col suo autore. '
    + 'Lastre del cielo: Digitized Sky Survey, © AURA e altri (CC BY-NC-SA 4.0), a colori dal CDS di Strasburgo. Figure delle costellazioni: Stellarium, CC BY-SA. Luna e pianeti: Oleg Pluton, CC BY 4.0, da immagini della NASA. Giove: NASA/ESA, Hubble, OPAL (A. Simon), CC BY 4.0. '
    + 'Il telescopio lo muove INDIGO.',
  noSky: 'Questo telefono non sa disegnare il cielo. Cerca per nome.',
  loadingSky: 'Carico il cielo…',

  degrees, number, hour, space: 'spazio',
};

// What the engine calls things, in few words. The codes are SIMBAD's.
const KINDS = {
  galassia: 'G GiG GiP GiC BiC IG PaG EmG SBG LSB H2G AGN SyG Sy1 Sy2 LIN rG bCG',
  'ammasso aperto': 'OpC', 'ammasso globulare': 'GlC', 'ammasso di stelle': 'Cl* As*',
  nebulosa: 'HII RNe ISM GNe BNe DNe Cld SFR EmO sh', 'nebulosa planetaria': 'PN', 'resto di supernova': 'SNR',
  quasar: 'QSO', pianeta: 'Pla', 'stella doppia': '**', stella: '*',
};
const kinds = Object.fromEntries(Object.entries(KINDS).flatMap(([word, codes]) => codes.split(' ').map(code => [code, word])));
export const kind = code => ['Sun', 'Moo'].includes(code) ? '' : kinds[code] || (code?.includes('*') ? 'stella' : 'oggetto');

// Names that the engine writes in the sky and that the search knows. What is not here keeps its own.
export const names = {
  W: 'O', NE: 'NE', SE: 'SE', NW: 'NO', SW: 'SO',
  Sun: 'Sole', Moon: 'Luna', Mercury: 'Mercurio', Venus: 'Venere', Mars: 'Marte', Jupiter: 'Giove', Saturn: 'Saturno', Uranus: 'Urano', Neptune: 'Nettuno',
  Polaris: 'Stella Polare', Sirius: 'Sirio', Procyon: 'Procione', Arcturus: 'Arturo', Regulus: 'Regolo', Pollux: 'Polluce', Castor: 'Castore', Spica: 'Spica',
  Pleiades: 'Pleiadi', Hyades: 'Iadi', 'Cave Nebula': 'Nebulosa Caverna', 'Small Sagittarius Star Cloud': 'Piccola Nube del Sagittario', 'Andromeda Nebula': 'Galassia di Andromeda', 'Great Orion Nebula': 'Nebulosa di Orione', 'Double Cluster': 'Ammasso Doppio',
  'Beehive Cluster': 'Presepe', 'Hercules Globular Cluster': 'Ammasso di Ercole', 'Triangulum Galaxy': 'Galassia del Triangolo',
  'Butterfly Cluster': 'Ammasso Farfalla', 'Wild Duck Cluster': 'Anatra Selvatica', 'Lagoon Nebula': 'Nebulosa Laguna', 'Omega Nebula': 'Nebulosa Omega',
  'Eagle Nebula': 'Nebulosa Aquila', 'Trifid Nebula': 'Nebulosa Trifida', 'Dumbbell Nebula': 'Nebulosa Manubrio', 'Ring Nebula': 'Nebulosa Anello',
  'Crab Nebula': 'Nebulosa Granchio', 'Owl Nebula': 'Nebulosa Gufo', 'Little Dumbbell Nebula': 'Piccolo Manubrio', 'North America Nebula': 'Nebulosa Nord America',
  'California Nebula': 'Nebulosa California', 'Heart Nebula': 'Nebulosa Cuore', 'Soul Nebula': 'Nebulosa Anima', 'Christmas Tree Cluster': 'Albero di Natale',
  'Helix Nebula': 'Nebulosa Elica', "Cat's Eye Nebula": 'Nebulosa Occhio di Gatto', 'Eskimo Nebula': 'Nebulosa Eschimese', 'Rosette Nebula': 'Nebulosa Rosetta',
  'Flame Nebula': 'Nebulosa Fiamma', 'Veil Nebula': 'Nebulosa Velo', 'East Veil Nebula': 'Velo Est', 'West Veil Nebula': 'Velo Ovest', 'Iris Nebula': 'Nebulosa Iris',
  'Crescent Nebula': 'Nebulosa Crescente', 'Bubble Nebula': 'Nebulosa Bolla', 'Saturn Nebula': 'Nebulosa Saturno', 'Cocoon Nebula': 'Nebulosa Bozzolo',
  'Needle Galaxy': 'Galassia Ago', 'Sculptor Galaxy': 'Galassia dello Scultore',
  "Bode's Galaxy": 'Galassia di Bode', 'Cigar Galaxy': 'Galassia Sigaro', 'Whirlpool Galaxy': 'Galassia Vortice', 'Sombrero Galaxy': 'Galassia Sombrero',
  'Pinwheel Galaxy': 'Galassia Girandola', 'Sunflower Galaxy': 'Galassia Girasole', 'Black Eye Galaxy': 'Galassia Occhio Nero', 'Virgo Galaxy': 'Virgo A',
};

// Worth a look without being asked for: what has an Italian name here, and all of Messier.
export const famous = (all, type) => type !== '*' && Boolean(names[all[0]] || all.some(n => /^M \d+$/.test(n)));

// What an object is called in our files: its NGC or IC number, else the one of Messier, else its first name.
export const key = names => names.find(n => /^(NGC|IC) \d+$/.test(n)) || names.find(n => /^M \d+$/.test(n)) || names[0];

// The names of an object in the order that serves: an Italian name if there is one, then the number that
// everybody uses (M, NGC, IC), then the nicknames, which only help the search.
export function called(all, type) {
  const own = all.map(n => names[n] || n), code = own.find(n => /^M \d+$/.test(n)) || own.find(n => /^(NGC|IC) \d+$/.test(n));
  return names[all[0]] || type?.includes('*') && type !== 'Cl*' || !code ? own : [code, ...own.filter(n => n !== code)];
}
