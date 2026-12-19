import { Injectable } from '@angular/core';
import { BehaviorSubject } from 'rxjs';

export interface ToastMessage {
  id: number;
  type: 'success' | 'error' | 'warning' | 'info';
  text: string;
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  private counter = 0;
  private readonly subject = new BehaviorSubject<ToastMessage[]>([]);
  readonly toasts$ = this.subject.asObservable();

  show(text: string, type: ToastMessage['type'] = 'info', durationMs = 4000): void {
    const id = ++this.counter;
    const next = [...this.subject.value, { id, type, text }];
    this.subject.next(next);
    if (durationMs > 0) {
      setTimeout(() => this.dismiss(id), durationMs);
    }
  }

  success(text: string): void {
    this.show(text, 'success', 3500);
  }

  error(text: string): void {
    this.show(text, 'error', 5500);
  }

  warning(text: string): void {
    this.show(text, 'warning', 4500);
  }

  dismiss(id: number): void {
    this.subject.next(this.subject.value.filter(t => t.id !== id));
  }
}
