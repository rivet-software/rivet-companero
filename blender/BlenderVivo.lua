--[[ rivet · BlenderVivo: rivet y Blender hablando en tu propia compu (con el addon "rivet para Blender").
  · BV.mandar(toma)            la toma va a Blender: un Armature por personaje (o el que ya estaba emparejado),
                               en una acción nueva (la de antes se queda guardada en Blender).
  · BV.traer(toma, actor)      lo que animaste en Blender regresa a la toma (un solo Ctrl+Z).
  · BV.vivo(true)              cada que cambias una clave en Blender, rivet la trae sola.
  · BV.rig(armadura)           arma en Studio tu rig de Blender: partes, Motor6D, controles con su forma,
                               IK / mirar / copiar giro / límites como restricciones de rivet.
  Seguridad: solo 127.0.0.1 (tu compu), con el código que te enseña el addon. Nada de internet.
  El descanso de cada articulación es la pose de antes de la toma (Li.poseOriginal), no la del frame de ahora:
  así mandar, animar en Blender y traer de regreso cae siempre en el mismo lugar.
]]
local HttpService = game:GetService("HttpService")
local ChangeHistoryService = game:GetService("ChangeHistoryService")

local BV = {}
BV.PUERTO = 34875
local BASE = "http://127.0.0.1:" .. BV.PUERTO
local CLAVE = "rivet_blender_codigo"

local E
function BV.con(motor) E = motor or E return BV end
local function plugin() return E and E.plugin end

---------------------------------------------------------------- código de emparejamiento
function BV.codigo()
	local pl = plugin()
	if not pl then return BV._codigo end
	local ok, v = pcall(pl.GetSetting, pl, CLAVE)
	return ok and type(v) == "string" and #v >= 4 and v or nil
end
function BV.ponerCodigo(c)
	c = tostring(c or ""):upper():gsub("%s", "")
	BV._codigo = c ~= "" and c or nil
	local pl = plugin()
	if pl then pcall(pl.SetSetting, pl, CLAVE, c) end
	BV._estado = nil
end

-- se cambia en las pruebas
BV._pedir = function(op) return HttpService:RequestAsync(op) end

-- ok, datos | motivo: sin_codigo, cerrado, codigo, permiso, error…
function BV.pedir(ruta, cuerpo)
	local c = BV.codigo()
	if not c then return false, "sin_codigo" end
	local op = { Url = BASE .. ruta, Method = cuerpo and "POST" or "GET", Headers = { ["X-Rivet-Codigo"] = c } }
	if cuerpo then
		op.Headers["Content-Type"] = "application/json"
		op.Body = HttpService:JSONEncode(cuerpo)
	end
	local ok, r = pcall(BV._pedir, op)
	if not ok then
		local el = tostring(r):lower()
		if el:find("permission", 1, true) or el:find("denied", 1, true) or el:find("not allowed", 1, true) then return false, "permiso" end
		if el:find("connect", 1, true) or el:find("refused", 1, true) or el:find("timeout", 1, true) or el:find("timed out", 1, true) then return false, "cerrado" end
		return false, "error: " .. tostring(r)
	end
	local okJ, d = pcall(HttpService.JSONDecode, HttpService, r.Body or "")
	if r.StatusCode == 403 then return false, "codigo" end
	if not r.Success or not okJ or type(d) ~= "table" or d.ok ~= true then
		return false, "error: " .. tostring(okJ and type(d) == "table" and d.error or r.StatusCode)
	end
	return true, d
end

BV.MOTIVO = {
	sin_codigo = "Escribe el código que sale en Blender (barra lateral N › rivet)",
	cerrado = "No encuentro a Blender. Ábrelo con el addon rivet prendido",
	codigo = "El código no coincide con el de Blender",
	permiso = "Studio no dejó a rivet hablar con 127.0.0.1",
}
function BV.textoMotivo(m) return BV.MOTIVO[m] or tostring(m) end

function BV.estado(fresco)
	if not fresco and BV._estado and os.clock() - (BV._cuando or 0) < 5 then return BV._estado, BV._info end
	local ok, d = BV.pedir("/hola")
	BV._estado = ok and "listo" or d
	BV._info = ok and d or nil
	BV._cuando = os.clock()
	return BV._estado, BV._info
end

---------------------------------------------------------------- cuentas
local function num(x)
	if x ~= x or math.abs(x) < 1e-7 then return 0 end
	return math.round(x * 1e5) / 1e5
end
local function lista(cf)
	local t = { cf:GetComponents() }
	for i = 1, 12 do t[i] = num(t[i]) end
	return t
end
local function deLista(t)
	if type(t) ~= "table" or #t < 12 then return nil end
	return CFrame.new(t[1], t[2], t[3], t[4], t[5], t[6], t[7], t[8], t[9], t[10], t[11], t[12])
end
BV.lista, BV.deLista = lista, deLista

-- curvas de rivet que Blender tiene igual (las demás se pasan frame a frame)
local A_BL = { Linear = "LINEAR", Constant = "CONSTANT", Sine = "SINE", Quad = "QUAD", Cubic = "CUBIC", Quart = "QUART",
	Quint = "QUINT", Expo = "EXPO", Exponential = "EXPO", Circ = "CIRC", Circular = "CIRC", Back = "BACK", Bounce = "BOUNCE",
	Bezier = "BEZIER" }
local DIR_BL = { In = "EASE_IN", Out = "EASE_OUT", InOut = "EASE_IN_OUT" }
function BV.curva(e)
	if e == nil then return "LINEAR", "AUTO" end
	if type(e) ~= "table" or e.h then return nil end
	local t = e.t or "Linear"
	if typeof(t) == "EnumItem" then t = t.Name end
	local b = A_BL[t]
	if not b then return nil end
	if b == "LINEAR" or b == "CONSTANT" or b == "BEZIER" then return b, "AUTO" end
	local d = e.d or "In"
	if typeof(d) == "EnumItem" then d = d.Name end
	if not DIR_BL[d] then return nil end
	return b, DIR_BL[d]
end

local function motoresDe(m)
	local t = {}
	for _, d in ipairs(m:GetDescendants()) do
		if d:IsA("Motor6D") and d.Part0 and d.Part1 and d.Part0:IsDescendantOf(m) and d.Part1:IsDescendantOf(m) then table.insert(t, d) end
	end
	return t
end

-- la forma que se ve de una parte (Blender la arma igual): caja, cabeza, bola, cilindro o cuña, y su tamaño visible
local function formaDe(x)
	local tam = x.Size
	local sm = x:FindFirstChildWhichIsA("SpecialMesh")
	if sm then
		local mt = sm.MeshType
		if mt == Enum.MeshType.Head then
			local dia = math.min(tam.X, tam.Z) * sm.Scale.X
			return "Head", Vector3.new(dia, tam.Y * sm.Scale.Y, dia)
		elseif mt == Enum.MeshType.Sphere then return "Sphere", tam * sm.Scale
		elseif mt == Enum.MeshType.Cylinder then return "Cylinder", tam * sm.Scale
		elseif mt == Enum.MeshType.Wedge then return "Wedge", tam * sm.Scale
		elseif mt == Enum.MeshType.Brick then return nil, tam * sm.Scale end
		return "Malla", tam -- malla de archivo (sombreros, pelo): su forma real no se puede leer, va como caja fantasma
	end
	if x:IsA("WedgePart") then return "Wedge", tam end
	if x:IsA("Part") then
		if x.Shape == Enum.PartType.Ball then return "Ball", tam end
		if x.Shape == Enum.PartType.Cylinder then return "Cylinder", tam end
	end
	return nil, tam
end
BV.formaDe = formaDe

local function original(mo)
	local Li = E and E.Linea
	if Li and Li.poseOriginal then
		local ok, v = pcall(Li.poseOriginal, mo, "C1")
		if ok and typeof(v) == "CFrame" then return v end
	end
	return mo.C1
end

---------------------------------------------------------------- la toma como datos para Blender
-- op.apariencia = función(modelo, parteDe, cfDescanso) -> lista de piezas (ver Apariencia), o nil = cajas
function BV.datos(t, op)
	op = op or {}
	local res = { actores = 0, huesos = 0, claves = 0, fuera = {} }
	local porInst = {}
	for _, p in ipairs(t.pistas) do
		local inst = p:objetivo()
		if inst then
			porInst[inst] = porInst[inst] or {}
			porInst[inst][p.prop] = p
		end
	end
	local hecho = {}
	-- Roblox mezcla el CFrame entero; Blender mezcla la posición y el giro del hueso por separado.
	-- Solo dan lo mismo si el hueso no se mueve de lugar o no gira: si hace las dos, ese tramo se hornea.
	local function mezcla(a, b)
		if type(a) ~= "table" or type(b) ~= "table" then return false end
		local ca, cb = deLista(a), deLista(b)
		local mueve = ca.Position.Magnitude > 1e-4 or cb.Position.Magnitude > 1e-4
		local _, ang = (ca.Rotation:Inverse() * cb.Rotation):ToAxisAngle()
		return mueve and math.abs(ang) > 1e-4
	end
	local function clavesDe(p, valorDe, conMezcla)
		local out = {}
		local ks = p.k or {}
		local horneada = p.tieneMods and p:tieneMods()
		local function poner(f, ip, ea) table.insert(out, { f, valorDe(p:en(f)), ip, ea }) end
		for q, k in ipairs(ks) do
			local sig = ks[q + 1]
			local ip, ea = BV.curva(k.e)
			if sig and (not ip or horneada or (conMezcla and ip ~= "CONSTANT" and mezcla(valorDe(k.v), valorDe(sig.v)))) then
				for f = k.f, sig.f - 1 do poner(f, "LINEAR", "AUTO") end
			else
				poner(k.f, ip or "LINEAR", ea or "AUTO")
			end
			if q % 50 == 0 then task.wait() end
		end
		return out
	end
	local actores = {}
	for _, a in ipairs(t.actores or {}) do
		local m = a.modelo
		if typeof(m) == "Instance" and m:IsA("Model") then
			local mots = motoresDe(m)
			if #mots > 0 then
				res.actores += 1
				local deParte = {}
				for _, mo in ipairs(mots) do deParte[mo.Part1] = mo end
				local usados, nombreDe = {}, {}
				for _, mo in ipairs(mots) do
					local n, k = mo.Part1.Name, 1
					while usados[n] do k += 1 n = mo.Part1.Name .. "." .. k end
					usados[n] = true
					nombreDe[mo] = n
				end
				local orden, visto = {}, {}
				local function meter(mo)
					if visto[mo] then return end
					visto[mo] = true
					local pm = deParte[mo.Part0]
					if pm then meter(pm) end
					table.insert(orden, mo)
				end
				for _, mo in ipairs(mots) do meter(mo) end
				-- la pose de descanso de cada parte (antes de la toma), de la raíz hacia afuera
				local cfD = {}
				local function descanso(parte)
					if cfD[parte] then return cfD[parte] end
					local mo = deParte[parte]
					if not mo then cfD[parte] = parte.CFrame return parte.CFrame end
					local c = descanso(mo.Part0) * mo.C0 * original(mo):Inverse()
					cfD[parte] = c
					return c
				end
				local huesos = {}
				for _, mo in ipairs(orden) do
					local papa = deParte[mo.Part0]
					local c1r = original(mo)
					local B = descanso(mo.Part0) * mo.C0
					local p = porInst[mo] and porInst[mo].C1
					local ks = {}
					if p then
						hecho[p] = true
						ks = clavesDe(p, function(v) return lista(typeof(v) == "CFrame" and v:Inverse() * c1r or CFrame.identity) end, true)
					end
					res.huesos += 1
					res.claves += #ks
					table.insert(huesos, { n = nombreDe[mo], papa = papa and nombreDe[papa] or nil, B = lista(B), c1 = lista(c1r), k = ks })
				end
				-- a qué hueso va cada parte (las soldadas van con la que las sostiene)
				local function huesoDe(parte, n, visto2)
					if n > 8 or visto2[parte] then return nil end
					visto2[parte] = true
					local mo = deParte[parte]
					if mo then return nombreDe[mo], parte end
					for _, j in ipairs(parte:GetJoints()) do
						local otro = (j.Part0 == parte) and j.Part1 or j.Part0
						if otro and otro ~= parte and otro:IsDescendantOf(m) then
							local h, base = huesoDe(otro, n + 1, visto2)
							if h then return h, base end
						end
					end
					return nil
				end
				local piezas = {}
				local deHueso = {}
				for i, x in ipairs(m:GetDescendants()) do
					if x:IsA("BasePart") and x.Name ~= "HumanoidRootPart" and x.Transparency < 0.95 then
						local h, base = huesoDe(x, 0, {})
						if h then
							-- dónde queda esta parte en la pose de descanso
							local cfx = descanso(base) * base.CFrame:ToObjectSpace(x.CFrame)
							deHueso[x] = { hueso = h, cf = cfx }
							local c = x.Color
							local fo, tv = formaDe(x)
							table.insert(piezas, { n = (x.Parent and x.Parent:IsA("Accoutrement")) and x.Parent.Name or x.Name, hueso = h, cf = lista(cfx), t = { num(tv.X), num(tv.Y), num(tv.Z) }, f = fo,
								c = { num(c.R), num(c.G), num(c.B) }, tr = (fo == "Malla" or x:IsA("MeshPart")) and math.max(0.6, num(x.Transparency)) or num(x.Transparency) })
						end
					end
					if i % 300 == 0 then task.wait() end
				end
				local entrada = { nombre = m.Name, huesos = huesos, cajas = piezas }
				-- la raíz (lo que camina el personaje entero) mueve el Armature completo
				-- (el Armature se pone donde está la raíz en reposo y sus huesos cuelgan de él)
				local hrp = m:FindFirstChild("HumanoidRootPart") or m.PrimaryPart
				if hrp and not deParte[hrp] then
					entrada.raiz0 = lista(descanso(hrp))
					local pr = porInst[hrp] and porInst[hrp].CFrame
					if pr then
						hecho[pr] = true
						if pr.k and #pr.k > 0 then
							entrada.raiz = clavesDe(pr, function(v) return lista(typeof(v) == "CFrame" and v or hrp.CFrame) end)
							res.claves += #entrada.raiz
						end
					end
				end
				if op.apariencia then
					local okA, ap = pcall(op.apariencia, m, deHueso)
					if okA and type(ap) == "table" then
						entrada.apariencia = ap
						res.apariencia = (res.apariencia or 0) + #(ap.piezas or {})
						for _, x in ipairs(ap.fuera or {}) do table.insert(res.fuera, x) end
					elseif not okA then
						table.insert(res.fuera, "apariencia: " .. tostring(ap))
					end
				end
				table.insert(actores, entrada)
			end
		end
	end
	local sueltos = {}
	for inst, props in pairs(porInst) do
		local p = props.CFrame
		if p and not hecho[p] and (inst:IsA("BasePart") or inst:IsA("Camera")) then
			hecho[p] = true
			local ks = clavesDe(p, function(v) return lista(typeof(v) == "CFrame" and v or CFrame.identity) end)
			local fov = props.FieldOfView
			local esCam = inst:IsA("Camera") or fov ~= nil or inst.Name:lower():find("cam") ~= nil
			local ft = {}
			if fov then
				hecho[fov] = true
				ft = clavesDe(fov, function(v) return tonumber(v) or 70 end)
			end
			res.claves += #ks + #ft
			local sz = inst:IsA("BasePart") and inst.Size or Vector3.one
			table.insert(sueltos, { n = inst.Name, cam = esCam, t = { num(sz.X), num(sz.Y), num(sz.Z) }, k = ks, fov = ft })
		end
	end
	for _, p in ipairs(t.pistas) do
		if not hecho[p] then
			local inst = p:objetivo()
			table.insert(res.fuera, ("%s · %s"):format(inst and inst.Name or "?", tostring(p.prop)))
		end
	end
	if t.hayCapas and t:hayCapas() then table.insert(res.fuera, "capas") end
	return { nombre = tostring(t.nombre), fps = t.fps or 60, largo = t.largo or 0, actores = actores, sueltos = sueltos }, res
end

function BV.mandar(t, op)
	if not t then return false, "Primero abre una toma" end
	local d, res = BV.datos(t, op)
	if #d.actores == 0 and #d.sueltos == 0 then return false, "La toma no tiene personajes ni cosas animadas" end
	local ok, r = BV.pedir("/toma", d)
	if not ok then return false, r end
	BV._rev = r.rev
	return true, res, r.resumen
end

---------------------------------------------------------------- de regreso: Blender -> toma
local function actorPorNombre(t, nombre)
	for _, a in ipairs(t.actores or {}) do
		if typeof(a.modelo) == "Instance" and a.modelo.Name == nombre then return a.modelo end
	end
	for _, a in ipairs(t.actores or {}) do
		if typeof(a.modelo) == "Instance" then return a.modelo end
	end
	return nil
end

-- d = respuesta de /traer. Pone las claves en las pistas C1 del personaje (reemplaza las de ese tramo)
function BV.aplicar(t, d, op)
	op = op or {}
	local Li = E and E.Linea
	if not (Li and t) then return false, "Primero abre una toma" end
	local m = op.modelo or actorPorNombre(t, d.actor)
	if not m then return false, "Esta toma no tiene a " .. tostring(d.actor) end
	local mots = {}
	local usados = {}
	for _, mo in ipairs(motoresDe(m)) do
		local n, k = mo.Part1.Name, 1
		while usados[n] do k += 1 n = mo.Part1.Name .. "." .. k end
		usados[n] = true
		mots[n] = mo
	end
	local pistas, plan = {}, {}
	local sinHueso = {}
	for h, ks in pairs(d.huesos or {}) do
		local mo = mots[h]
		if mo then
			local c1r = deLista(d.c1 and d.c1[h]) or original(mo)
			local pista = Li.pistaC1(mo)
			if pista then
				table.insert(pistas, pista)
				table.insert(plan, { pista = pista, c1 = c1r, ks = ks })
			end
		else
			table.insert(sinHueso, h)
		end
	end
	-- la raíz: el Armature entero se movió en Blender -> CFrame de la HumanoidRootPart
	local hrp = m:FindFirstChild("HumanoidRootPart") or m.PrimaryPart
	if hrp and type(d.raiz) == "table" and #d.raiz > 0 then
		local pr = Li.pista(hrp, "CFrame", true)
		if pr then
			table.insert(pistas, pr)
			table.insert(plan, { pista = pr, raiz = true, ks = d.raiz })
		end
	end
	if #plan == 0 then return false, "Ningún hueso de Blender coincide con " .. m.Name end
	local fps = Li.fps and Li.fps() or 60
	local esc = (tonumber(d.fps) and d.fps > 0) and fps / d.fps or 1
	local n = 0
	local function hacer()
		for _, x in ipairs(plan) do
			local fs = {}
			for _, k in ipairs(x.ks) do table.insert(fs, math.round(k[1] * esc)) end
			if #fs > 0 then
				-- lo que había en ese tramo se reemplaza por lo de Blender
				local a, b = fs[1], fs[#fs]
				for _, f in ipairs(Li.frames(x.pista)) do
					if f >= a and f <= b then Li.quitarClave(x.pista, f) end
				end
			end
			for i, k in ipairs(x.ks) do
				local key = deLista(k[2])
				if key then
					local e = { t = k[3] or "Linear", d = k[4] or "In" }
					if e.t == "Linear" then e = nil end
					Li.ponerClave(x.pista, fs[i], x.raiz and key or x.c1 * key:Inverse(), e or { t = "Linear" })
					n += 1
				end
			end
		end
	end
	if op.sinDeshacer or not Li.conDeshacer then hacer() else Li.conDeshacer("Traer de Blender", pistas, hacer) end
	t.sucia = true
	BV._rev = d.rev
	if E.emit then pcall(E.emit, "claves") end
	if Li.irA and Li.frame then pcall(Li.irA, Li.frame() or 0) end
	return true, n, sinHueso
end

function BV.traer(t, actor, op)
	if not t then return false, "Primero abre una toma" end
	local ok, d = BV.pedir("/traer?actor=" .. HttpService:UrlEncode(actor or "") .. ((op and op.hornear) and "&hornear=1" or ""))
	if not ok then return false, d end
	return BV.aplicar(t, d, op)
end

-- todos los personajes de la toma que Blender tiene emparejados (los demás no se tocan)
function BV.traerTodo(t, op)
	if not t then return false, "Primero abre una toma" end
	local ok, info = BV.pedir("/hola")
	if not ok then return false, info end
	local hay = {}
	for _, a in ipairs(info.armaduras or {}) do if a.actor and a.actor ~= "" then hay[a.actor] = true end end
	local total, nombres, sinHueso = 0, {}, {}
	for _, a in ipairs(t.actores or {}) do
		local m = a.modelo
		if typeof(m) == "Instance" and hay[m.Name] then
			local okT, n, sh = BV.traer(t, m.Name, op)
			if okT then
				total += n
				table.insert(nombres, m.Name)
				for _, h in ipairs(sh or {}) do table.insert(sinHueso, h) end
			elseif n ~= "sin_animacion" and not tostring(n):find("sin_animacion", 1, true) then
				return false, n
			end
		end
	end
	if #nombres == 0 then return false, "ninguno" end
	return true, total, nombres, sinHueso
end

---------------------------------------------------------------- en vivo
-- pregunta cada medio segundo si cambió algo en Blender; si sí, lo trae (cada vez es un Ctrl+Z)
function BV.vivo(si, alTraer)
	BV._vivoId = (BV._vivoId or 0) + 1
	BV._vivo = si and true or false
	if not si then return end
	local id = BV._vivoId
	task.spawn(function()
		local fallos = 0
		while BV._vivo and BV._vivoId == id do
			task.wait(0.5)
			if not (BV._vivo and BV._vivoId == id) then break end
			local Li = E and E.Linea
			local t = Li and Li.toma and Li.toma()
			if t and not (Li.reproduciendo and Li.reproduciendo()) then
				local ok, r = BV.pedir("/rev")
				if ok then
					fallos = 0
					if BV._rev ~= nil and r.rev ~= BV._rev then
						local okT, a, b = BV.traerTodo(t)
						if alTraer then pcall(alTraer, okT, a, b) end
					elseif BV._rev == nil then
						BV._rev = r.rev
					end
				else
					fallos += 1
					if fallos >= 6 then
						BV._vivo = false
						if alTraer then pcall(alTraer, false, r) end
					end
				end
			end
		end
	end)
end
function BV.enVivo() return BV._vivo == true end

---------------------------------------------------------------- tu rig de Blender en Studio
local IZQ = Color3.fromRGB(95, 140, 210)
local DER = Color3.fromRGB(210, 95, 95)
local CEN = Color3.fromRGB(255, 196, 64)
local function ladoDe(n)
	local l = n:lower()
	if l:find("%.l$") or l:find("_l$") or l:find("left") or l:find("%.l%.") or l:find("izq") then return IZQ end
	if l:find("%.r$") or l:find("_r$") or l:find("right") or l:find("%.r%.") or l:find("der") then return DER end
	return CEN
end

-- arma el Model. d = respuesta de /rig. Regresa modelo, informe { partes, controles, restricciones = {hechas, fuera} }
function BV.armarRig(d, op)
	op = op or {}
	local inf = { partes = 0, controles = 0, hechas = {}, fuera = {} }
	local rec = ChangeHistoryService:TryBeginRecording("rivet: rig de Blender")
	local m = Instance.new("Model")
	m.Name = op.nombre or d.nombre
	m:SetAttribute("rivetBlender", d.nombre)
	local objeto = deLista(d.objeto) or CFrame.identity
	local raiz = Instance.new("Part")
	raiz.Name = "HumanoidRootPart"
	raiz.Size = Vector3.new(1, 1, 1)
	raiz.CFrame = objeto
	raiz.Transparency = 1
	raiz.Anchored = true
	raiz.CanCollide = false
	raiz.Parent = m
	m.PrimaryPart = raiz
	local cajaDe = {}
	for _, c in ipairs(d.mallas or {}) do cajaDe[c.hueso] = c end
	local parteDe = {}
	local marcoDe = {}
	local motorDe = {}
	local porNombre = {}
	for _, h in ipairs(d.huesos or {}) do porNombre[h.n] = h end
	local hechos = {}
	local function hacer(h)
		if hechos[h.n] then return parteDe[h.n] end
		hechos[h.n] = true
		local papa = h.papa and porNombre[h.papa] and hacer(porNombre[h.papa]) or raiz
		local J = deLista(h.cf) or CFrame.identity
		marcoDe[h.n] = J
		local p = Instance.new("Part")
		p.Name = h.n
		p.CanCollide = false
		p.Massless = true
		p.Anchored = false
		p.TopSurface = Enum.SurfaceType.Smooth
		p.BottomSurface = Enum.SurfaceType.Smooth
		local caja = cajaDe[h.n]
		local largo = math.max(0.05, tonumber(h.largo) or 0.5)
		if caja then
			local c = caja.centro
			p.CFrame = J * CFrame.new(c[1], c[2], c[3])
			p.Size = Vector3.new(math.max(0.05, caja.tam[1]), math.max(0.05, caja.tam[2]), math.max(0.05, caja.tam[3]))
			local col = caja.color or { 0.8, 0.8, 0.8 }
			p.Color = Color3.new(col[1], col[2], col[3])
			inf.partes += 1
		else
			-- hueso sin malla: una barrita a lo largo del hueso (el hueso de Blender va por el +Z de Roblox)
			p.CFrame = J * CFrame.new(0, 0, largo / 2)
			p.Size = Vector3.new(math.min(0.3, largo * 0.15 + 0.05), math.min(0.3, largo * 0.15 + 0.05), largo)
			p.Color = ladoDe(h.n)
			p.Material = Enum.Material.Neon
			if h.forma or not h.deforma then
				p.Transparency = 1
			else
				p.Transparency = 0.5
			end
		end
		if h.oculto then p:SetAttribute("rivetOculto", true) end
		if h.colecciones and #h.colecciones > 0 then p:SetAttribute("rivetColeccion", table.concat(h.colecciones, ", ")) end
		p.Parent = m
		local mo = Instance.new("Motor6D")
		mo.Name = h.n
		mo.Part0 = papa
		mo.Part1 = p
		mo.C0 = papa.CFrame:ToObjectSpace(J)
		mo.C1 = p.CFrame:ToObjectSpace(J)
		mo.Parent = papa
		parteDe[h.n] = p
		motorDe[h.n] = mo
		-- la forma del control (custom shape), dibujada encima para verla y agarrarla
		if h.forma and h.forma.verts and #h.forma.verts > 0 then
			local w = Instance.new("WireframeHandleAdornment")
			w.Name = "rivetControl"
			w.Adornee = p
			w.CFrame = p.CFrame:ToObjectSpace(J)
			w.Color3 = ladoDe(h.n)
			w.AlwaysOnTop = true
			w.Thickness = 2
			local vs = {}
			for i, v in ipairs(h.forma.verts) do vs[i] = Vector3.new(v[1], v[2], v[3]) end
			for _, a in ipairs(h.forma.aristas or {}) do
				local a1, b1 = vs[a[1] + 1], vs[a[2] + 1]
				if a1 and b1 then w:AddLine(a1, b1) end
			end
			w.Parent = p
			p:SetAttribute("rivetControl", true)
			-- para poder agarrarlo con el mouse: la parte toma el tamaño de su forma
			local lo, hi = vs[1], vs[1]
			for _, v in ipairs(vs) do lo = lo:Min(v) hi = hi:Max(v) end
			local tam = (hi - lo):Max(Vector3.new(0.15, 0.15, 0.15))
			if not caja then
				local cen = (lo + hi) / 2
				p.Size = tam
				p.CFrame = J * CFrame.new(cen)
				mo.C1 = p.CFrame:ToObjectSpace(J)
				w.CFrame = p.CFrame:ToObjectSpace(J)
			end
			inf.controles += 1
		end
		return p
	end
	for i, h in ipairs(d.huesos or {}) do
		hacer(h)
		if i % 100 == 0 then task.wait() end
	end
	local ac = Instance.new("AnimationController")
	ac.Parent = m
	Instance.new("Animator").Parent = ac
	m:SetAttribute("rivetShapeKeys", #(d.shape_keys or {}))
	m.Parent = op.padre or workspace
	-- lo que Blender tiene y no pasa: se dice claro
	if #(d.shape_keys or {}) > 0 then table.insert(inf.fuera, ("%d caras (shape keys): Roblox no tiene"):format(#d.shape_keys)) end
	if #(d.drivers or {}) > 0 then table.insert(inf.fuera, ("%d drivers: hazlos con Restricciones › fórmula"):format(#d.drivers)) end
	inf.modelo = m
	inf.motorDe = motorDe
	inf.parteDe = parteDe
	if rec then ChangeHistoryService:FinishRecording(rec, Enum.FinishRecordingOperation.Commit) end
	return m, inf
end

local NOMBRE_R = { IK = "alcanzar (IK)", LIMIT_ROTATION = "límite de giro", COPY_ROTATION = "copiar giro", DAMPED_TRACK = "mirar",
	TRACK_TO = "mirar", LOCKED_TRACK = "mirar", COPY_LOCATION = "copiar posición", COPY_TRANSFORMS = "copiar todo", CHILD_OF = "hijo de",
	STRETCH_TO = "estirar hacia", SPLINE_IK = "IK de curva", ARMATURE = "armature", LIMIT_LOCATION = "límite de posición",
	COPY_SCALE = "copiar tamaño", LIMIT_SCALE = "límite de tamaño", TRANSFORMATION = "transformación", ACTION = "acción" }
local function nombreR(c) return c.hueso .. " · " .. (NOMBRE_R[c.tipo] or c.tipo:lower()) end

-- las restricciones de Blender como restricciones de rivet (necesitan una toma abierta con el rig adentro)
function BV.restricciones(m, d, inf)
	local Rs = E and E.Restricciones
	local hechas, fuera = {}, {}
	if not Rs then
		for _, c in ipairs(d.restricciones or {}) do table.insert(fuera, nombreR(c)) end
		return hechas, fuera
	end
	local function parte(objetivo, sub)
		if sub and sub ~= "" then return inf.parteDe[sub] end
		return nil
	end
	for _, c in ipairs(d.restricciones or {}) do
		local mo = inf.motorDe[c.hueso]
		local ok, r = false, nil
		if c.apagada then
			table.insert(fuera, nombreR(c) .. " (apagada)")
		elseif not mo then
			table.insert(fuera, nombreR(c))
		elseif c.tipo == "IK" and (c.cadena == 2 or c.cadena == 0 or c.cadena == nil) and parte(c.objetivo, c.sub) then
			ok, r = pcall(Rs.alcanzar, m, mo, parte(c.objetivo, c.sub))
		elseif (c.tipo == "DAMPED_TRACK" or c.tipo == "TRACK_TO" or c.tipo == "LOCKED_TRACK") and parte(c.objetivo, c.sub) then
			ok, r = pcall(Rs.mirar, m, mo, parte(c.objetivo, c.sub))
		elseif c.tipo == "COPY_ROTATION" and parte(c.objetivo, c.sub) then
			ok, r = pcall(Rs.copiar, m, mo, parte(c.objetivo, c.sub), c.influencia or 1)
		elseif c.tipo == "LIMIT_ROTATION" and c.limites then
			local lim = {}
			for _, e in ipairs({ "x", "y", "z" }) do
				local l = c.limites[e]
				if l and l[1] then lim[e] = math.round(math.deg(math.max(math.abs(l[2]), math.abs(l[3])))) end
			end
			ok, r = pcall(Rs.limitar, m, mo, lim)
		end
		if ok and r then
			table.insert(hechas, nombreR(c))
		elseif not c.apagada and mo then
			table.insert(fuera, nombreR(c) .. (c.tipo == "IK" and c.cadena and c.cadena > 2 and " (cadena de " .. c.cadena .. ")" or ""))
		end
	end
	return hechas, fuera
end

function BV.rig(armadura, op)
	op = op or {}
	-- un nombre que no choque con lo que ya hay en el mundo (el emparejamiento va por nombre)
	if not op.nombre and armadura then
		local base, k = armadura, 1
		local padre = op.padre or workspace
		op.nombre = base
		while padre:FindFirstChild(op.nombre) do
			k += 1
			op.nombre = ("%s (Blender%s)"):format(base, k > 2 and " " .. (k - 1) or "")
		end
	end
	local nombre = op.nombre or armadura
	local ok, d = BV.pedir("/rig?armadura=" .. HttpService:UrlEncode(armadura or "") .. "&actor=" .. HttpService:UrlEncode(nombre or "*"))
	if not ok then return false, d end
	if op.nombre == nil then op.nombre = d.nombre end
	local m, inf = BV.armarRig(d, op)
	return true, m, inf, d
end

return BV
