import { Component } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css'
})
export class AppComponent {
  name = localStorage.getItem('datastraw_name') || 'User';
  constructor(private router: Router) {}
  get isLogin() { return this.router.url === '/login'; }
  logout() { localStorage.clear(); this.router.navigate(['/login']); }
}
