# Seguridad en Angular — Referencia Completa

## Modelo de Seguridad Angular

| Amenaza       | Protección Angular                          | Responsabilidad del Dev |
|---|---|---|
| XSS           | Sanitización automática en templates        | No usar bypassSecurityTrust* con datos externos |
| CSRF          | HttpClientXsrfModule automático             | Configurar cookie XSRF-TOKEN en servidor |
| XSSI          | Strip automático de `)]}'`                  | Backend debe incluir prefijo |
| Clickjacking  | No protección directa                       | X-Frame-Options + CSP en servidor |
| Open Redirect | No protección directa                       | Validar URLs antes de redirect |

## XSS: Prevención

```typescript
// ❌ VULNERABLE — inyección XSS directa
@Component({ template: '<div [innerHTML]="userContent"></div>' })

// ✅ SEGURO — interpolación escapada automáticamente
@Component({ template: '<p>{{ userContent }}</p>' })

// ✅ SEGURO — Renderer2 para manipulación DOM
@Directive({ selector: '[appSafeContent]' })
export class SafeContentDirective {
  private readonly renderer = inject(Renderer2);
  private readonly el       = inject(ElementRef);

  @Input() set appSafeContent(value: string) {
    // textContent escapa HTML automáticamente
    this.renderer.setProperty(this.el.nativeElement, 'textContent', value);
  }
}

// ⚠️ ÚLTIMO RECURSO — Solo con contenido 100% confiable (CMS propio)
@Component({})
export class RichContentComponent {
  private readonly sanitizer = inject(DomSanitizer);

  @Input() set htmlContent(value: string) {
    // Advertencia: bypassSecurityTrust* desactiva la sanitización de Angular
    // Solo usar si el HTML viene de una fuente bajo tu control total
    this._safeHtml = this.sanitizer.bypassSecurityTrustHtml(value);
  }
  _safeHtml: SafeHtml = '';
}
```

## Token Storage: Estrategia Recomendada

```
Access Token  → Memoria (variable JS) — vida corta (15 min)
               Pros: Inmune a XSS (JS no puede robarlo de memoria de otra tab)
               Cons: Se pierde al refrescar página

Refresh Token → HttpOnly Cookie — vida larga (7 días)
               Pros: JS no puede leerlo (protegido contra XSS)
               Cons: Requiere CSRF protection

❌ NUNCA: JWT en localStorage — vulnerable a XSS
❌ NUNCA: JWT en sessionStorage — también vulnerable a XSS
```

```typescript
// auth.service.ts — Patrón seguro con token en memoria
@Injectable({ providedIn: 'root' })
export class AuthService {
  private accessToken = signal<string | null>(null); // En memoria, no en storage

  isAuthenticated = computed(() => this.accessToken() !== null);

  login(credentials: LoginDTO): Observable<void> {
    return this.http.post<LoginResponse>('/api/auth/login', credentials, {
      withCredentials: true  // Permite que el servidor setee HttpOnly Cookie
    }).pipe(
      tap(response => {
        this.accessToken.set(response.accessToken); // Solo en memoria
        // El refreshToken llega como HttpOnly Cookie automáticamente
      }),
      map(() => void 0)
    );
  }

  refreshToken(): Observable<string> {
    return this.http.post<{ accessToken: string }>('/api/auth/refresh', null, {
      withCredentials: true  // Envía HttpOnly Cookie automáticamente
    }).pipe(
      tap(r => this.accessToken.set(r.accessToken)),
      map(r => r.accessToken)
    );
  }

  getAccessToken(): string | null {
    return this.accessToken();
  }

  logout(): void {
    this.accessToken.set(null);
    this.http.post('/api/auth/logout', null, { withCredentials: true }).subscribe();
    inject(Router).navigate(['/login']);
  }
}
```

## CSRF Protection

```typescript
// app.config.ts — Habilitar XSRF protection automática
export const appConfig: ApplicationConfig = {
  providers: [
    provideHttpClient(
      withFetch(),
      withXsrfConfiguration({
        cookieName: 'XSRF-TOKEN',    // Nombre de la cookie del servidor
        headerName: 'X-XSRF-TOKEN', // Header que Angular añade automáticamente
      })
    ),
  ]
};

// El servidor debe:
// 1. Setear cookie XSRF-TOKEN (no HttpOnly, Angular debe leerla)
// 2. Validar header X-XSRF-TOKEN en cada mutación (POST, PUT, DELETE, PATCH)
```

## Auth Interceptor Completo

```typescript
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth   = inject(AuthService);
  const router = inject(Router);

  // Pasar requests a dominios externos sin token
  if (!req.url.startsWith(environment.apiUrl)) return next(req);

  const token = auth.getAccessToken();
  const authReq = token
    ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
    : req;

  return next(authReq).pipe(
    catchError((error: HttpErrorResponse) => {
      if (error.status === 401) {
        // Intentar refrescar el token una vez
        return auth.refreshToken().pipe(
          switchMap(newToken => {
            const retryReq = req.clone({
              setHeaders: { Authorization: `Bearer ${newToken}` }
            });
            return next(retryReq);
          }),
          catchError(refreshError => {
            auth.logout(); // Token expirado — cerrar sesión
            return throwError(() => refreshError);
          })
        );
      }
      return throwError(() => error);
    })
  );
};
```

## Content Security Policy (CSP)

```nginx
# nginx.conf — Configuración CSP en servidor (RECOMENDADO)
add_header Content-Security-Policy
  "default-src 'self';
   script-src  'self' 'nonce-{NONCE}';
   style-src   'self' 'unsafe-inline';
   img-src     'self' data: https:;
   connect-src 'self' https://api.yourdomain.com;
   font-src    'self';
   frame-ancestors 'none';" always;

add_header X-Frame-Options         "DENY"                              always;
add_header X-Content-Type-Options  "nosniff"                          always;
add_header Referrer-Policy         "strict-origin-when-cross-origin"  always;
add_header Permissions-Policy      "geolocation=(), microphone=()"    always;
```

## Guards de Autenticación

```typescript
// auth.guard.ts
export const authGuard: CanActivateFn = (_route, state) => {
  const auth   = inject(AuthService);
  const router = inject(Router);
  if (auth.isAuthenticated()) return true;
  return router.createUrlTree(['/login'], {
    queryParams: { returnUrl: state.url }
  });
};

// role.guard.ts
export const roleGuard = (requiredRole: UserRole): CanActivateFn =>
  () => {
    const auth   = inject(AuthService);
    const router = inject(Router);
    if (auth.hasRole(requiredRole)) return true;
    return router.createUrlTree(['/forbidden']);
  };

// app.routes.ts — Aplicación de guards
{
  path: 'admin',
  canActivate: [authGuard, roleGuard('ADMIN')],
  loadChildren: () => import('./features/admin/admin.routes'),
}
```

## Checklist de Seguridad por PR

```
[ ] Sin [innerHTML] con datos del usuario
[ ] Sin bypassSecurityTrust* con datos externos
[ ] Access token en memoria, no en localStorage
[ ] withCredentials: true en requests que necesitan cookies
[ ] XSRF protection configurado
[ ] Guards en todas las rutas protegidas
[ ] Requests externos no reciben el token de autorización
[ ] Variables de entorno no expuestas en el bundle
[ ] CSP configurado en el servidor
[ ] Headers de seguridad (X-Frame-Options, nosniff) configurados
```
