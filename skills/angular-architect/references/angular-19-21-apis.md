# APIs Modernas de Angular (v19 - v21)

Esta referencia contiene los patrones y APIs introducidos o estabilizados entre Angular 19 y 21, indispensables para el desarrollo moderno sin RxJS boilerplate y arquitecturas Zoneless.

## 1. Data Fetching Reactivo: `resource()` y `rxResource()`

Las APIs de recursos integran la obtención asíncrona de datos directamente en el grafo de Signals, manejando estados de carga, errores y cancelaciones automáticamente.

### `resource()` (Promesas / fetch)
```typescript
import { Component, signal, resource } from '@angular/core';

@Component({...})
export class UserProfileComponent {
  readonly id = signal(1);

  // Auto-fetch cuando 'id' cambia
  readonly userResource = resource({
    request: () => this.id(),
    loader: async ({ request: id, abortSignal }) => {
      const response = await fetch(`/api/users/${id}`, { signal: abortSignal });
      if (!response.ok) throw new Error('Usuario no encontrado');
      return response.json();
    }
  });

  // Signals derivados: .value(), .isLoading(), .error()
}
```

### `rxResource()` (Observables / HttpClient)
```typescript
import { Component, signal, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { rxResource } from '@angular/core/rxjs-interop';

@Component({...})
export class ProductComponent {
  private readonly http = inject(HttpClient);
  readonly query = signal('');

  readonly searchResource = rxResource({
    request: () => this.query(),
    loader: ({ request: q }) => this.http.get<Product[]>(`/api/search?q=${q}`)
  });
}
```

---

## 2. Estado Derivado Mutable: `linkedSignal()` (v19+)

A diferencia de `computed()` (read-only), `linkedSignal` permite derivar un valor inicial basado en otro Signal, pero **sigue siendo modificable**. Si el Signal origen cambia, se reinicia.

```typescript
import { signal, linkedSignal } from '@angular/core';

export class InvoiceComponent {
  readonly totalAmount = signal(1000);
  readonly defaultDiscount = signal(10); // 10%

  // Se inicializa calculando. Si cambia total, se recalcula.
  readonly appliedDiscount = linkedSignal({
    source: this.totalAmount,
    computation: () => (this.totalAmount() * this.defaultDiscount() / 100),
  });

  applyManualDiscountCode() {
    this.appliedDiscount.set(250); // Writable, a diferencia de computed()
  }
}
```

---

## 3. Signal Forms (v21 - Experimental)

Reemplazo tipado y reactivo para Reactive Forms. Sin `ControlValueAccessor`, validación por esquema.

```typescript
import { Component, signal } from '@angular/core';
import { form } from '@angular/forms/signals'; 
import { required, email, minLength } from '@angular/forms/validators';

@Component({
  template: `
    <input type="email" [formField]="authForm.email" />
    <input type="password" [formField]="authForm.password" />
    
    @if (authForm.email().touched() && authForm.email().errors(); as e) {
      <span class="error">El correo es inválido</span>
    }
    <button [disabled]="!authForm.valid()">Login</button>
  `
})
export class LoginComponent {
  readonly model = signal({ email: '', password: '' });

  readonly authForm = form(this.model, (path) => {
    path.email.validators(required(), email());
    path.password.validators(required(), minLength(8));
  });

  resetForm() {
    this.authForm.email.value.set(''); // Type-safe, sin patchValue
  }
}
```

---

## 4. SSR: Rutas Render Múltiples e Incremental Hydration

### ServerRoutes (RenderMode por ruta)
```typescript
// app.routes.server.ts
import { RenderMode, ServerRoute } from '@angular/ssr';

export const serverRoutes: ServerRoute[] = [
  { path: 'login',     mode: RenderMode.Server },    // SSR dinámico
  { path: 'dashboard', mode: RenderMode.Client },    // CSR puro
  { path: 'about',     mode: RenderMode.Prerender }, // SSG estático
  { path: '**',        mode: RenderMode.Prerender }
];
```

### Hydration Incremental
```typescript
// app.config.ts
export const appConfig = {
  providers: [
    provideClientHydration(withIncrementalHydration())
  ]
};
```
```html
@defer (hydrate on viewport) {
  <app-heavy-interactive-chart [data]="metrics()" />
} @placeholder {
  <div class="skeleton">Cargando gráfico interactivo...</div>
}
```

> **Event Replay** (v19+): Angular captura clicks/interactions que ocurran antes de hidratar
> y los ejecuta automáticamente cuando el JS termina de cargarse.

---

## 5. TanStack Query (`injectQuery`) — Data Fetching Empresarial

```typescript
import { Component, signal } from '@angular/core';
import { injectQuery } from '@tanstack/angular-query-experimental';

// Requiere: provideAngularQuery(new QueryClient()) en app.config.ts

@Component({
  template: `
    @if (usersQuery.isLoading()) { <spinner /> }
    @if (usersQuery.data(); as users) { <table [data]="users"></table> }
  `
})
export class UsersComponent {
  readonly filter = signal('active');

  readonly usersQuery = injectQuery(() => ({
    queryKey: ['users', this.filter()],
    queryFn: () => this.usersService.fetchUsers(this.filter()),
    staleTime: 5 * 60 * 1000,  // Caché válida 5 min
    enabled: !!this.filter()
  }));
}
```

---

## 6. Angular Aria — Componentes Headless Accesibles (v21 Dev Preview)

```bash
npm install @angular/aria
```

Provee 8 patrones UI (Accordion, Combobox, Grid, Listbox, Menu, Tabs, Toolbar, Tree) con:
- **ARIA completo** automático (roles, labels, live regions)
- **Keyboard navigation** nativa (arrow keys, Home/End, Escape)
- **Focus management** sin código manual
- **Cero estilos** — 100% personalizable con CSS propio

---

## 7. Vitest — Runner de Tests (v21 Default)

```bash
ng generate config vitest             # Configuración avanzada
ng g @schematics/angular:refactor-jasmine-vitest  # Migrar tests existentes
ng test                               # Ejecutar con Vitest
ng test --coverage                    # Con cobertura
```

Sintaxis `describe/it/expect` compatible con Jasmine. Ejecución ~10x más rápida.

---

## 8. Angular MCP — AI-First CLI Tooling (v21)

Angular 21 incluye un servidor **Model Context Protocol (MCP)** integrado en el CLI que da a los LLMs (Claude, Copilot, Antigravity) acceso en tiempo real a:
- Documentación Angular actualizada
- Estructura del workspace actual
- Best practices vigentes

Esto resuelve el problema de IAs generando código obsoleto al darles contexto nativo del framework.
