import { createRoot } from 'react-dom/client';
import './app.css';
import { App } from './App';

export function mountAdmin(root: HTMLElement): void {
  createRoot(root).render(<App />);
}
