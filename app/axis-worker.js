// Finds the stars around the pole in a thread of its own: a picture without them costs a second or two, and STOP must not wait.
import { recognise, sky } from './axis.js';

onmessage = ({ data: { id, points, how, when } }) => postMessage({ id, answer: recognise(points, how, sky(when)) });
