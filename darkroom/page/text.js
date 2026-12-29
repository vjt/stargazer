// Every word on the page, in two languages: the browser says which one.
const number = (x, digits = 0) => x.toLocaleString(locale, { maximumFractionDigits: digits });
const time = seconds => new Date(seconds * 1000).toLocaleString(locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

const it = {
  process: 'Elabora', empty: 'Ancora niente. Metti le foto nella cartella e premi Elabora.', silent: 'Il servizio non risponde.',
  steps: { read: 'Leggo le foto', look: 'Guardo le foto nuove', place: 'Cerco dove guardava il telescopio', add: 'Sommo' },
  held: 'Aspetto: la macchina adesso serve tutta ad altri.',
  idle: seen => seen ? `Fermo. ${number(seen.pictures)} foto grezze viste.` : 'Fermo.',
  writing: n => n === 1 ? 'Un file era ancora in copia: quando ha finito, premi di nuovo.' : `${number(n)} file erano ancora in copia: quando hanno finito, premi di nuovo.`,
  others: n => n === 1 ? 'Un file non è una foto grezza che conosco (.cr2).' : `${number(n)} file non sono foto grezze che conosco (.cr2).`,
  states: { waiting: 'In attesa', adding: 'Sommo', denoise: 'Aspetta che venga tolto il rumore', done: 'Finita', failed: 'Non riuscita', gone: 'Le sue foto grezze non ci sono più' },
  since: s => `dal ${time(s)}`, made: s => `Finita: ${time(s)}`, old: 'La foto qui sopra è ancora quella di prima.',
  why: { changed: 'i file sono cambiati mentre lavoravo: premi di nuovo quando la copia è finita', catalogue: 'Manca il catalogo delle stelle: si scarica una volta, con «catalogue» (vedi README).' },
  darks: n => n ? `${number(n)} dark` : 'senza dark', flats: n => n ? `${number(n)} flat` : 'senza flat',
  light: (seconds, focal) => `${seconds < 90 ? number(seconds) + ' s' : number(seconds / 60) + ' min'} di luce, ${number(focal)} mm`, used: (n, of) => n < of ? `, usate ${number(n)} su ${number(of)}` : '',
  notes: { 'camera colours': 'Colori della macchina: le stelle non erano d’accordo.' },
  folder: { none: '', thrown: 'Nella cartella l’avevi buttata: non ce la rimetto.', changed: 'Nella cartella ce n’è una non mia, o cambiata da te: la lascio.', refused: 'Non riesco a scrivere nella cartella.' },
  undated: 'Senza data',
  aside: { damaged: 'rovinate o copiate a metà', undated: 'senza data', unsure: 'non si capisce che cosa sono', camera: 'di una macchina che non conosco', short: 'con meno di 5 secondi', wide: 'fatte con un grandangolo',
    unplaced: 'dove le stelle non dicono il posto', few: 'da sole: dello stesso posto ne servono 3' },
  left: 'Lasciate fuori: ', log: 'Che cosa ha detto Siril',
};
const en = {
  process: 'Process', empty: 'Nothing yet. Put the pictures into the folder and press Process.', silent: 'The service does not answer.',
  steps: { read: 'Reading the pictures', look: 'Looking at the new pictures', place: 'Finding where the telescope looked', add: 'Adding up' },
  held: 'Waiting: somebody else needs the whole machine now.',
  idle: seen => seen ? `Idle. ${number(seen.pictures)} raw pictures seen.` : 'Idle.',
  writing: n => n === 1 ? 'One file was still being copied: when it is finished, press again.' : `${number(n)} files were still being copied: when they are finished, press again.`,
  others: n => n === 1 ? 'One file is no raw picture that I know (.cr2).' : `${number(n)} files are no raw pictures that I know (.cr2).`,
  states: { waiting: 'Waiting', adding: 'Adding up', denoise: 'Waiting for the denoise', done: 'Finished', failed: 'Failed', gone: 'Its raw pictures are not here any more' },
  since: s => `since ${time(s)}`, made: s => `Finished: ${time(s)}`, old: 'The picture above is still the one from before.',
  why: { changed: 'the files changed while I worked: press again when the copy is finished', catalogue: 'The star catalogue is missing: it is downloaded once, with “catalogue” (see the README).' },
  darks: n => n ? `${number(n)} darks` : 'no darks', flats: n => n ? `${number(n)} flats` : 'no flats',
  light: (seconds, focal) => `${seconds < 90 ? number(seconds) + ' s' : number(seconds / 60) + ' min'} of light, ${number(focal)} mm`, used: (n, of) => n < of ? `, ${number(n)} of ${number(of)} used` : '',
  notes: { 'camera colours': 'Colours of the camera: the stars did not agree.' },
  folder: { none: '', thrown: 'You threw it away in the folder: I do not put it back.', changed: 'In the folder there is one that is not mine, or that you changed: I leave it.', refused: 'I cannot write into the folder.' },
  undated: 'Without a date',
  aside: { damaged: 'damaged or half copied', undated: 'without a date', unsure: 'not clear what they are', camera: 'from a camera that I do not know', short: 'shorter than 5 seconds', wide: 'taken with a wide lens',
    unplaced: 'where the stars do not tell the place', few: 'alone: 3 of the same place are needed' },
  left: 'Left out: ', log: 'What Siril said',
};

export const language = navigator.language.startsWith('it') ? 'it' : 'en';
export const locale = navigator.language.startsWith(language) ? navigator.language : language;  // how a date and a number are written: British is not American
export const text = { it, en }[language];
export { number };
