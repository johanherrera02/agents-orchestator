# TypeScript Avanzado para Angular

## tsconfig.json Recomendado

```json
{
  "compilerOptions": {
    "strict": true,
    "noImplicitAny": true,
    "strictNullChecks": true,
    "strictFunctionTypes": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "exactOptionalPropertyTypes": true,
    "useUnknownInCatchVariables": true,
    "noUncheckedIndexedAccess": true,
    "forceConsistentCasingInFileNames": true
  }
}
```

## Generics en Servicios

```typescript
// Generic HTTP service base
@Injectable({ providedIn: 'root' })
export class CrudService<T extends { id: string }> {
  protected readonly http = inject(HttpClient);
  protected readonly baseUrl!: string;

  getAll(): Observable<T[]> {
    return this.http.get<T[]>(this.baseUrl);
  }

  getById(id: string): Observable<T> {
    return this.http.get<T>(`${this.baseUrl}/${id}`);
  }

  create(dto: Omit<T, 'id'>): Observable<T> {
    return this.http.post<T>(this.baseUrl, dto);
  }

  update(id: string, dto: Partial<Omit<T, 'id'>>): Observable<T> {
    return this.http.patch<T>(`${this.baseUrl}/${id}`, dto);
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/${id}`);
  }
}

// Extensión para un dominio específico
@Injectable({ providedIn: 'root' })
export class UsersService extends CrudService<User> {
  protected override readonly baseUrl = '/api/users';

  // Métodos adicionales del dominio
  getByRole(role: UserRole): Observable<User[]> {
    return this.http.get<User[]>(`${this.baseUrl}/role/${role}`);
  }
}
```

## Utility Types en Práctica Angular

```typescript
interface User {
  id: string;
  name: string;
  email: string;
  password: string;
  role: UserRole;
  createdAt: Date;
  updatedAt: Date;
}

// DTOs limpios
type UserDTO        = Omit<User, 'password'>;
type CreateUserDTO  = Omit<User, 'id' | 'createdAt' | 'updatedAt'>;
type UpdateUserDTO  = Partial<Omit<User, 'id' | 'createdAt'>>;
type UserPreview    = Pick<User, 'id' | 'name'>;
type ImmutableUser  = Readonly<User>;

// Mapped type personalizado
type Nullable<T>   = { [K in keyof T]: T[K] | null };
type Optional<T>   = { [K in keyof T]?: T[K] };

// ApiResponse genérica
type ApiResponse<T> = {
  data: T;
  status: number;
  message: string;
  timestamp: string;
};

type PaginatedResponse<T> = ApiResponse<T[]> & {
  pagination: { page: number; limit: number; total: number; pages: number };
};
```

## Discriminated Unions para Estado UI

```typescript
// Estado de peticiones HTTP — elimina null checks
type AsyncState<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'success'; data: T }
  | { status: 'error';   error: Error };

// Uso con Signals en componente
readonly state = signal<AsyncState<User[]>>({ status: 'idle' });

// TypeScript narrowing automático en template
// @if (state().status === 'success') { state().data  ← TypeScript sabe que data existe }
// @if (state().status === 'error')   { state().error ← TypeScript sabe que error existe }

// Acción de usuario — type-safe
type UserAction =
  | { type: 'SELECT';  payload: string }
  | { type: 'DELETE';  payload: string }
  | { type: 'CREATE';  payload: CreateUserDTO }
  | { type: 'REFRESH' };

function handleAction(action: UserAction) {
  switch (action.type) {
    case 'SELECT':  return selectUser(action.payload);    // payload: string ✓
    case 'CREATE':  return createUser(action.payload);    // payload: CreateUserDTO ✓
    case 'REFRESH': return loadUsers();                   // sin payload ✓
  }
}
```

## Type Guards

```typescript
// Type guard básico
function isUser(value: unknown): value is User {
  return (
    typeof value === 'object' &&
    value !== null &&
    'id' in value &&
    typeof (value as User).id === 'string' &&
    'email' in value
  );
}

// Type guard con Zod (recomendado para APIs externas)
import { z } from 'zod';

const UserSchema = z.object({
  id:    z.string().uuid(),
  name:  z.string().min(1),
  email: z.string().email(),
  role:  z.enum(['ADMIN', 'EDITOR', 'VIEWER']),
});

type User = z.infer<typeof UserSchema>;  // Tipo inferido automáticamente

// Validación en servicio
getUser(id: string): Observable<User> {
  return this.http.get<unknown>(`/api/users/${id}`).pipe(
    map(data => UserSchema.parse(data))  // Lanza si no cumple el schema
  );
}
```

## Template Literal Types

```typescript
type HttpMethod   = 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH';
type ApiEndpoint  = `/api/${string}`;
type EventName    = `on${Capitalize<string>}`;

// Branded Types — evitan confundir IDs de diferentes entidades
type UserId    = string & { readonly _brand: 'UserId' };
type ProductId = string & { readonly _brand: 'ProductId' };

const toUserId    = (id: string): UserId    => id as UserId;
const toProductId = (id: string): ProductId => id as ProductId;

// TypeScript error si se mezclan
function getUser(id: UserId): Observable<User> { ... }
// getUser(productId)  ← Error de compilación ✓
```

## Evitar "any" — Estrategias

```typescript
// ❌ Siempre evitar
function process(data: any) {
  return data.items.map((i: any) => i.name);
}

// ✅ Opción 1: Tipo explícito
function process(data: ApiResponse<Item[]>): string[] {
  return data.data.map(i => i.name);
}

// ✅ Opción 2: unknown + type guard
function process(data: unknown): string[] {
  const response = ApiResponseSchema.parse(data);
  return response.data.map(i => i.name);
}

// ✅ Opción 3: Generic con constraint
function extractNames<T extends { name: string }>(items: T[]): string[] {
  return items.map(i => i.name);
}

// Único uso legítimo de any: librerías sin tipos (@types no disponible)
// Siempre aislar en un adapter/wrapper
function adaptLegacyLib(input: unknown): ProcessedData {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const result = (legacyLib as any).process(input);
  return LegacyOutputSchema.parse(result);
}
```
