# Migración Angular 10 → 21 — Guía Incremental

## Principio Fundamental

> **Nunca reescribir todo a la vez.** Migrar incrementalmente, feature por feature,
> manteniendo producción estable en cada paso.

## Breaking Changes Críticos por Versión

| Versión | Cambio más importante | Acción requerida |
|---|---|---|
| v12 | View Engine deprecado, Ivy obligatorio | Verificar librerías compatibles con Ivy |
| v13 | View Engine eliminado, IE11 sin soporte | Remover polyfills IE11 |
| v14 | Typed Forms, inject() disponible | Migrar FormControl a FormControl<T> |
| v15 | Standalone estables, guards funcionales | Empezar a migrar guards y directivas |
| v16 | Signals (preview), Required inputs | Experimentar con Signals en features nuevas |
| v17 | @if/@for/@switch, @defer, Vite default | Migrar template syntax, actualizar build |
| v18 | Zoneless (experimental), Material 3 | Evaluar zoneless en features aisladas |
| v19 | Standalone default, httpResource, Event Replay | Standalone ya no requiere `standalone: true` explícito |
| v20 | Signals stable, Hydration incremental | Migrar BehaviorSubject → signal(). Node 18 y TS <5.8 dropped |
| v21 | Zoneless default, Signal Forms, Vitest default, Angular Aria | Habilitar zoneless en app completa. Karma será removido en v22 |

## Proceso de Migración Paso a Paso

### Fase 0: Preparación (antes de actualizar)
```bash
# 1. Asegurar cobertura de tests antes de migrar
ng test --code-coverage

# 2. Auditar dependencias problemáticas
npm audit
ng update --all --dry-run

# 3. Crear rama de migración
git checkout -b migration/angular-21
```

### Fase 1: Actualización de Versión (una versión a la vez)
```bash
# SIEMPRE actualizar una versión a la vez, no saltar versiones
# Angular 10 → 11 → 12 → ... → 21

# Actualizar Angular core + CLI
ng update @angular/core@12 @angular/cli@12

# Resolver breaking changes
# Ejecutar tests
ng test

# Commit y avanzar a la siguiente versión
git add . && git commit -m "chore: upgrade to Angular 12"

# Repetir hasta Angular 21
```

### Fase 2: Migrar a Standalone Components
```bash
# Schematic automático de Angular (v15.2+)
ng generate @angular/core:standalone

# Opciones del schematic:
# 1. "Convert all components/directives/pipes to standalone"
#    → Añade standalone: true, mueve imports del módulo al componente
# 2. "Remove unnecessary NgModule classes"
#    → Elimina módulos que solo tienen declarations
# 3. "Bootstrap the application using standalone APIs"
#    → Migra main.ts a bootstrapApplication()

# Verificar después de cada paso
ng build --configuration=production
ng test
```

```typescript
// ANTES: NgModule
@NgModule({
  declarations: [UserListComponent, UserCardComponent],
  imports: [CommonModule, RouterModule],
  exports: [UserListComponent],
  providers: [UserService]
})
export class UsersModule {}

// DESPUÉS: Standalone (resultado del schematic)
@Component({
  standalone: true,
  imports: [NgIf, NgFor, RouterLink], // Imports directos
})
export class UserListComponent {}

// app.config.ts reemplaza app.module.ts
export const appConfig: ApplicationConfig = {
  providers: [
    provideRouter(routes),
    provideHttpClient(withInterceptors([authInterceptor])),
    provideAnimationsAsync(),
  ]
};
```

### Fase 3: Migrar Control Flow Syntax
```bash
# Schematic automático (Angular 17+)
ng generate @angular/core:control-flow

# Migra *ngIf → @if, *ngFor → @for, *ngSwitch → @switch
```

```html
<!-- ANTES -->
<div *ngIf="user; else loading">{{ user.name }}</div>
<ng-template #loading><span>Cargando...</span></ng-template>

<li *ngFor="let item of items; trackBy: trackById">{{ item.name }}</li>

<!-- DESPUÉS -->
@if (user) {
  <div>{{ user.name }}</div>
} @else {
  <span>Cargando...</span>
}

@for (item of items; track item.id) {
  <li>{{ item.name }}</li>
}
```

### Fase 4: Migrar State a Signals (incremental)
```typescript
// PATRÓN DE MIGRACIÓN: BehaviorSubject → Signal
// Hacer componente a componente, no todo de golpe

// ANTES: BehaviorSubject clásico
@Injectable({ providedIn: 'root' })
export class UserStateService {
  private readonly _users   = new BehaviorSubject<User[]>([]);
  private readonly _loading = new BehaviorSubject<boolean>(false);

  users$   = this._users.asObservable();
  loading$ = this._loading.asObservable();

  setUsers(users: User[])   { this._users.next(users); }
  setLoading(v: boolean)    { this._loading.next(v); }
}

// DESPUÉS: Signals modernos
@Injectable({ providedIn: 'root' })
export class UserStateService {
  readonly users    = signal<User[]>([]);
  readonly isLoading = signal(false);
  readonly count    = computed(() => this.users().length);

  setUsers(users: User[]) { this.users.set(users); }
}

// PUENTE durante migración: Observable legacy → Signal nuevo
// En componente que consume ambos:
readonly legacyData = toSignal(this.legacyService.data$, { initialValue: [] });
```

### Fase 5: Migrar Change Detection a OnPush
```typescript
// Aplicar componente a componente
// Prerequisito: El componente NO debe depender de mutación de objetos

// Checklist antes de activar OnPush en un componente:
// [ ] Usa Signals o Observables para estado (no propiedades mutables)
// [ ] Los @Input() son inmutables (objetos nuevos en cada cambio)
// [ ] No usa setTimeout/setInterval sin ChangeDetectorRef.markForCheck()
// [ ] No depende de variables globales mutables

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush, // Añadir
})
export class MyComponent {
  // Ahora solo re-renderiza cuando:
  // 1. Un Signal que usa en el template cambia
  // 2. Un @Input() recibe una nueva referencia
  // 3. Un Observable con async pipe emite
  // 4. Se llama markForCheck() o detectChanges()
}
```

### Fase 6: Habilitar Zoneless (Angular 18+)
```bash
# Herramienta de análisis Angular 21
ng generate @angular/core:onpush_zoneless_migration
# Identifica componentes que necesitan ajustes antes de ir zoneless
```

```typescript
// app.config.ts — Habilitar zoneless gradualmente
export const appConfig: ApplicationConfig = {
  providers: [
    // Angular 18-20: experimental
    provideExperimentalZonelessChangeDetection(),

    // Angular 21: estable
    // provideZonelessChangeDetection(),
  ]
};

// angular.json — Remover zone.js cuando todos los tests pasen
// "polyfills": ["zone.js"]  →  eliminar esta línea
```

### Fase 7: Migrar a Vitest (Angular 21+)
```bash
# Schematic automático para migrar de Jasmine a Vitest
ng g @schematics/angular:refactor-jasmine-vitest

# Generar configuración avanzada de Vitest
ng generate config vitest

# Ejecutar tests con Vitest
ng test                    # Vitest por defecto en v21
ng test --coverage         # Con cobertura
```

> **Nota:** La sintaxis `describe/it/expect` es compatible. El schematic renombra imports
> y ajusta configuración automáticamente. Karma será eliminado completamente en Angular v22.

### Fase 8: Adoptar Signal Forms (Angular 21+ — Experimental)
```typescript
// Signal Forms reemplazan Reactive Forms con tipado completo
// Adoptarlos solo en features NUEVAS, no migrar forms existentes aún
import { form } from '@angular/forms/signals';
import { required, email } from '@angular/forms/validators';

const model = signal({ email: '', password: '' });
const myForm = form(model, (path) => {
  path.email.validators(required(), email());
});
// myForm.email.value()  → Signal<string>
// myForm.valid()        → Signal<boolean>
```

## Migración de RxJS 6 → 7

```typescript
// Cambios principales RxJS 6 → 7

// ANTES: import de operadores desde rxjs/operators
import { map, filter } from 'rxjs/operators';
import { Subject } from 'rxjs';

// DESPUÉS: todo desde 'rxjs' (tree-shaking mejorado)
import { map, filter, Subject } from 'rxjs';

// ANTES: throwError con valor
throwError('Error message');

// DESPUÉS: throwError con factory
throwError(() => new Error('Error message'));

// ANTES: toPromise()
const value = await observable.toPromise();

// DESPUÉS: firstValueFrom / lastValueFrom
import { firstValueFrom, lastValueFrom } from 'rxjs';
const value = await firstValueFrom(observable);
```

## Reducción de Deuda Técnica

### Prioridad Alta (seguridad/estabilidad)
1. Librerías con vulnerabilidades conocidas → actualizar o reemplazar
2. Suscripciones sin cleanup → añadir takeUntilDestroyed
3. Tokens en localStorage → migrar a memoria + HttpOnly Cookie
4. any en servicios HTTP → añadir tipos

### Prioridad Media (mantenibilidad)
5. Componentes >300 líneas → descomponer en Smart + Presentational
6. Lógica de negocio en componentes → mover a servicios
7. *ngIf/*ngFor → @if/@for (mejora rendimiento en Angular 20+)
8. Guards de clase → guards funcionales

### Prioridad Baja (modernización)
9. BehaviorSubject → signal() (cuando el componente ya es OnPush)
10. NgModules → Standalone (usando el schematic automático)
11. Constructor DI → inject() (en código nuevo principalmente)
12. Activar zoneless (cuando todo lo anterior esté completo)

## Herramientas de Migración Disponibles

```bash
# Actualización guiada
ng update                                    # Ver qué se puede actualizar
ng update @angular/core @angular/cli         # Actualizar + aplicar migrations

# Schematics automáticos
ng generate @angular/core:standalone         # NgModules → Standalone
ng generate @angular/core:control-flow       # *ngIf → @if, etc.
ng generate @angular/core:onpush_zoneless_migration  # Análisis para zoneless
ng g @schematics/angular:refactor-jasmine-vitest     # Jasmine → Vitest
ng generate config vitest                            # Config avanzada Vitest

# Herramientas de análisis
ng build --stats-json                        # Analizar bundle
npx webpack-bundle-analyzer dist/stats.json  # Visualizar bundle
npx @angular/cli generate environments      # Migrar environments
```
