# RxJS y Asincronía en Angular — Referencia

## Cuándo Usar Cada Herramienta

```
Signal       → Estado reactivo local/global que la UI consume directamente
computed()   → Valores derivados de otros Signals (memoizado)
effect()     → Side-effects cuando un Signal cambia (localStorage, analytics)
toSignal()   → Convertir Observable a Signal para consumir en template
Observable   → Streams continuos, HTTP, WebSockets, eventos complejos
Promise      → APIs nativas del browser (Clipboard, Geolocation, File)
async-await  → Lógica secuencial one-shot fuera de Angular context
```

## Patrones HTTP Correctos

### Patrón 1: toSignal (recomendado para datos simples)
```typescript
@Component({ standalone: true, changeDetection: ChangeDetectionStrategy.OnPush })
export class ProductsComponent {
  private readonly productsService = inject(ProductsService);

  // Auto-subscribe + auto-cleanup + expone como Signal para el template
  readonly products = toSignal(
    this.productsService.getAll(),
    { initialValue: [] }
  );
}
```

### Patrón 2: takeUntilDestroyed (para lógica adicional)
```typescript
@Component({})
export class OrdersComponent implements OnInit {
  private readonly destroyRef    = inject(DestroyRef);
  private readonly ordersService = inject(OrdersService);
  readonly orders   = signal<Order[]>([]);
  readonly hasNew   = signal(false);

  ngOnInit() {
    this.ordersService.getAll().pipe(
      takeUntilDestroyed(this.destroyRef), // Cleanup automático
      tap(orders => this.hasNew.set(orders.some(o => o.isNew)))
    ).subscribe(orders => this.orders.set(orders));
  }
}
```

### Patrón 3: Búsqueda con cancelación (switchMap)
```typescript
@Component({})
export class SearchComponent {
  readonly query   = signal('');
  readonly results = signal<SearchResult[]>([]);

  constructor() {
    // toObservable convierte el Signal a Observable para usar operadores RxJS
    toObservable(this.query).pipe(
      debounceTime(300),
      distinctUntilChanged(),
      filter(q => q.length >= 2),
      switchMap(q =>                        // Cancela petición anterior
        this.searchService.search(q).pipe(
          catchError(() => of([]))          // Error silencioso en búsqueda
        )
      ),
      takeUntilDestroyed()
    ).subscribe(r => this.results.set(r));
  }
}
```

### Patrón 4: Peticiones en paralelo
```typescript
// Cargar datos independientes en paralelo
loadDashboard(): Observable<DashboardData> {
  return forkJoin({
    users:    this.usersService.getAll(),
    products: this.productsService.getAll(),
    orders:   this.ordersService.getRecent(),
  }).pipe(
    map(({ users, products, orders }) => ({
      userCount:    users.length,
      productCount: products.length,
      recentOrders: orders,
    }))
  );
}
```

### Patrón 5: Peticiones secuenciales (una depende de la otra)
```typescript
// Primero obtener el usuario, luego sus órdenes
loadUserOrders(userId: string): Observable<Order[]> {
  return this.usersService.getById(userId).pipe(
    switchMap(user => this.ordersService.getByUser(user.id)),
    catchError(err => {
      this.error.set(err.message);
      return EMPTY;
    })
  );
}
```

## Prevención de Memory Leaks

### ✅ Método 1: takeUntilDestroyed (preferido en Angular 16+)
```typescript
// En componente: inject DestroyRef
private readonly destroyRef = inject(DestroyRef);

ngOnInit() {
  interval(1000).pipe(
    takeUntilDestroyed(this.destroyRef)  // Se cancela automáticamente
  ).subscribe(n => this.counter.set(n));
}
```

### ✅ Método 2: async pipe en template (zero boilerplate)
```typescript
// En componente
readonly products$ = this.productsService.getAll();

// En template — Angular subscribe y unsubscribe automáticamente
// @for (product of products$ | async; track product.id) { }
```

### ✅ Método 3: toSignal (más moderno)
```typescript
// Subscribe automático + cleanup automático + Signal para template
readonly products = toSignal(this.productsService.getAll(), { initialValue: [] });
```

### ❌ Anti-patterns de memory leak
```typescript
// ❌ 1. Subscribe sin cleanup
ngOnInit() {
  this.service.data$.subscribe(d => this.data = d); // LEAK
}

// ❌ 2. interval/timer sin cancelar
ngOnInit() {
  setInterval(() => this.refresh(), 5000); // LEAK — usa interval() de RxJS
}

// ❌ 3. fromEvent sin cleanup
ngOnInit() {
  fromEvent(document, 'click').subscribe(() => {}); // LEAK
}
```

## Operadores RxJS Más Usados en Angular

```typescript
// HTTP
retry({ count: 3, delay: 1000 })    // Reintentar con delay
timeout(10_000)                      // Timeout de 10 segundos
catchError(handleError)              // Manejo de errores

// Transformación
map(data => transform(data))         // Transformar emisiones
switchMap(id => getById(id))         // Cancelar petición anterior (búsquedas)
concatMap(item => save(item))        // Cola secuencial (sin cancelar)
mergeMap(item => process(item))      // Paralelo sin límite
exhaustMap(evt => submit(form))      // Ignorar hasta que complete (forms)

// Filtrado
filter(Boolean)                      // Eliminar falsy
distinctUntilChanged()               // Solo cuando cambia
debounceTime(300)                    // Esperar pausa (búsquedas)
throttleTime(500)                    // Máximo cada 500ms (scroll)
takeUntil(destroy$)                  // Cancelar cuando otro emite
take(1)                              // Solo primera emisión

// Combinación
forkJoin([a$, b$])                   // Esperar que todos completen
combineLatest([a$, b$])              // Última emisión de cada uno
withLatestFrom(auth$)                // Combinar sin suscribirse a auth$
startWith(initialValue)              // Valor inicial antes del primer emit
```

## Error Handling Global

```typescript
// error.interceptor.ts — Manejo centralizado de errores HTTP
export const errorInterceptor: HttpInterceptorFn = (req, next) => {
  const notify = inject(NotificationService);
  const router  = inject(Router);

  return next(req).pipe(
    catchError((error: HttpErrorResponse) => {
      // No notificar errores de autenticación (los maneja authInterceptor)
      if (error.status === 401) return throwError(() => error);

      const message = error.error?.message ?? getDefaultMessage(error.status);
      notify.error(message);

      if (error.status === 403) router.navigate(['/forbidden']);
      if (error.status === 503) router.navigate(['/maintenance']);

      return throwError(() => new ApiError(error.status, message));
    })
  );
};

function getDefaultMessage(status: number): string {
  const messages: Record<number, string> = {
    400: 'Datos inválidos',
    403: 'Sin permisos para esta acción',
    404: 'Recurso no encontrado',
    409: 'Conflicto con el estado actual',
    422: 'Error de validación',
    500: 'Error interno del servidor',
    503: 'Servicio no disponible',
  };
  return messages[status] ?? 'Error inesperado';
}
```

## Interoperabilidad Signal ↔ Observable

```typescript
// Observable → Signal (uso en template, cleanup automático)
readonly users = toSignal(this.usersService.getAll(), {
  initialValue: [],          // Valor mientras carga
  requireSync: false,        // No lanzar si es async
});

// Signal → Observable (para usar operadores RxJS)
readonly searchResults$ = toObservable(this.searchQuery).pipe(
  debounceTime(300),
  switchMap(q => this.search(q))
);

// Signal → Observable → Signal (pipeline completo)
readonly filteredProducts = toSignal(
  toObservable(this.filter).pipe(
    debounceTime(200),
    switchMap(f => this.productsService.getFiltered(f))
  ),
  { initialValue: [] }
);
```

## resource() / rxResource() — Alternativa a HTTP + subscribe (Angular 19+)

En apps modernas con Signals, `resource()` y `rxResource()` reemplazan el patrón manual
de suscribirse a un Observable HTTP y guardar el resultado en un Signal.

```typescript
// ❌ ANTES: pipe + subscribe + takeUntilDestroyed + signal manual
ngOnInit() {
  this.http.get<User>(`/api/users/${this.userId()}`).pipe(
    takeUntilDestroyed(this.destroyRef)
  ).subscribe({
    next: user => this.user.set(user),
    error: err => this.error.set(err.message)
  });
}

// ✅ DESPUÉS: rxResource (auto-cancel, auto-re-fetch, built-in loading/error)
readonly userResource = rxResource({
  request: () => this.userId(),
  loader: ({ request: id }) => this.http.get<User>(`/api/users/${id}`)
});
// userResource.value()      → Signal<User | undefined>
// userResource.isLoading()  → Signal<boolean>
// userResource.error()      → Signal<unknown>
```

## Tabla de Decisión: ¿Qué Usar para Data Fetching?

| Escenario | Herramienta | Por qué |
|---|---|---|
| HTTP one-shot simple | `toSignal(http.get())` | Mínimo boilerplate, sin re-fetch |
| HTTP que depende de un Signal | `resource()` / `rxResource()` | Auto re-fetch + cancel + loading/error gratis |
| HTTP + caché + stale-while-revalidate | `injectQuery()` (TanStack) | Caché en memoria, dedup, background refetch |
| Stream WebSocket / SSE | `Observable` + `toSignal()` | Flujo continuo, no aplica resource |
| Peticiones paralelas independientes | `forkJoin()` + `toSignal()` | Espera todos, mapea resultado |
| Petición secuencial (A depende de B) | `switchMap()` o `resource()` anidado | Cancelación automática |
