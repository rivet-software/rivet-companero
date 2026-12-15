--[[ rivet · BlenderVivo: rivet y Blender hablando en tu propia compu (con el addon "rivet para Blender").
  · BV.mandar(toma)            la toma va a Blender: un Armature por personaje (o el que ya estaba emparejado),
                               en una acción nueva (la de antes se queda guardada en Blender).
  · BV.traer(toma, actor)      lo que animaste en Blender regresa a la toma (un solo Ctrl+Z).
  · BV.vivo(true)              cada que cambias una clave en Blender, rivet la trae sola, y lo que
                                cambias en rivet (también Ctrl+Z) se va solo a Blender.
  · BV.rig(armadura)           arma en Studio tu rig de Blender: partes, Motor6D, controles con su forma,
                               IK (también de cadena larga) / mirar / copiar giro / límites / drivers sencillos
                               como restricciones de rivet.
  · BV.mallaPoner(rig, malla)  tu malla de verdad (el .fbx que sacó el addon, importado en Studio) sobre ese rig:
                               se alinea sola y cada Bone sigue a la parte que se llama igual.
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
	if r.StatusCode == 403 then return false, (okJ and type(d) == "table" and d.error == "espera") and "espera" or "codigo" end
	if not r.Success or not okJ or type(d) ~= "table" or d.ok ~= true then
		return false, "error: " .. tostring(okJ and type(d) == "table" and d.error or r.StatusCode)
	end
	return true, d
end

BV.MOTIVO = {
	sin_codigo = "Escribe el código que sale en Blender (barra lateral N › rivet)",
	cerrado = "No encuentro a Blender. Ábrelo con el addon rivet prendido",
	codigo = "El código no coincide con el de Blender",
	espera = "Muchos códigos equivocados seguidos. Espera un minuto y escribe el que sale en Blender",
	permiso = "Studio no dejó a rivet hablar con 127.0.0.1",
	conflicto_blender = "El .blend de esta toma tiene cosas hechas en Blender que rivet no tiene. No se encimó nada: elige Traer de Blender o Mandar a Blender",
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
		local out, hz = {}, {}
		local ks = p.k or {}
		local horneada = p.tieneMods and p:tieneMods()
		local function poner(f, ip, ea) table.insert(out, { f, valorDe(p:en(f)), ip, ea }) end
		for q, k in ipairs(ks) do
			local sig = ks[q + 1]
			local ip, ea = BV.curva(k.e)
			if sig and (not ip or horneada or (conMezcla and ip ~= "CONSTANT" and mezcla(valorDe(k.v), valorDe(sig.v)))) then
				for f = k.f, sig.f - 1 do
					if f > k.f then
						poner(f, "LINEAR", "AUTO")
						table.insert(hz, f)
					else
						-- la clave de verdad lleva su curva (un frame después ya no se nota; el rig R6 IK sí la usa)
						poner(f, ip or "LINEAR", ea or "AUTO")
					end
				end
			else
				poner(k.f, ip or "LINEAR", ea or "AUTO")
			end
			if q % 50 == 0 then task.wait() end
		end
		-- hz: los frames que se hornearon (no son claves tuyas). El rig R6 IK de Blender no los necesita:
		-- mueve sus controles entre tus claves, y si les pone clave, al regresar llenaba de claves tu toma
		return out, hz
	end
	local okT0, Toma0 = pcall(function() return require(script.Parent.Toma) end)
	if not okT0 then Toma0 = nil end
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
					local ks, hz = {}, nil
					if p then
						hecho[p] = true
						ks, hz = clavesDe(p, function(v) return lista(typeof(v) == "CFrame" and v:Inverse() * c1r or CFrame.identity) end, true)
					end
					res.huesos += 1
					res.claves += #ks
					-- placas de los pies (IK, como el IKTarget de Blender): si en una clave el pie no alcanzaba su placa,
					-- va cuánto le faltaba (espacio del HumanoidRootPart) para que en Blender la placa quede donde está en rivet
					local placas
					if p and Toma0 and Toma0.cuerpoEn and (mo.Part1.Name == "Left Leg" or mo.Part1.Name == "Right Leg") then
						for _, k in ipairs(p.k or {}) do
							if k.pie and k.pv == k.v and typeof(k.v) == "CFrame" then
								local okC, hcf, tcf = pcall(Toma0.cuerpoEn, p, mo, k.f)
								if okC and hcf and tcf then
									local pieK = hcf:PointToObjectSpace(tcf * mo.C0 * k.v:Inverse() * Vector3.new(0, -mo.Part1.Size.Y / 2 + 0.1, 0))
									local d = k.pie - pieK
									if d.Magnitude <= 0.05 then d = Vector3.zero end
									-- y cómo está girada la placa (el polo de la rodilla va con ella, como el IKTarget de Blender)
									local g = typeof(k.pg) == "CFrame" and k.pg or CFrame.identity
									local _, _, _, r00, r01, r02, r10, r11, r12, r20, r21, r22 = g:GetComponents()
									placas = placas or {}
									-- y la cadera movida (el muslo, UpperLeg de Blender), espacio del HumanoidRootPart
									local c = typeof(k.pc) == "Vector3" and k.pc or Vector3.zero
									table.insert(placas, { k.f, d.X, d.Y, d.Z, r00, r01, r02, r10, r11, r12, r20, r21, r22, c.X, c.Y, c.Z })
								end
							end
						end
					end
					table.insert(huesos, { n = nombreDe[mo], papa = papa and nombreDe[papa] or nil, B = lista(B), c1 = lista(c1r), k = ks,
						hz = (hz and #hz > 0) and hz or nil, placas = placas })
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
					-- los accesorios (gorros, pelo) son mallas que no se pueden leer: como cajas tapaban la cabeza
					if x:IsA("BasePart") and x.Name ~= "HumanoidRootPart" and x.Transparency < 0.95 and not x:FindFirstAncestorWhichIsA("Accoutrement") then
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
	-- las cámaras de rivet (Workspace.rivet_camaras) van como cámaras de Blender: posición, giro y zoom.
	-- Los cortes van como marcadores de cámara de Blender (cambia de cámara en el mismo frame que en rivet).
	local camB, cortesB, activaB = {}, nil, nil
	local Ca = nil
	pcall(function() Ca = require(script.Parent.Camara) end)
	if Ca and Ca.camaras then
		local function pistaDe(inst, prop) local x = inst and porInst[inst] return x and x[prop] end
		for _, m in ipairs(Ca.camaras()) do
			local lente = Ca.lente(m)
			if lente then
				local propias = {}
				for inst, props in pairs(porInst) do
					if inst == m or inst:IsDescendantOf(m) then
						for _, p in pairs(props) do hecho[p] = true table.insert(propias, p) end
					end
				end
				local pZ = pistaDe(Ca.ajuste(m, "Zoom"), "Value")
				local ft = pZ and clavesDe(pZ, function(v) return Ca.fovDeMM(tonumber(v) or 35) end)
					or { { 0, Ca.fov(m), "CONSTANT", "AUTO" } }
				local ks
				local pL = pistaDe(lente, "CFrame")
				if Ca.tipo(m) ~= "pro" or not Ca._lenteCalculado then
					ks = pL and clavesDe(pL, function(v) return lista(typeof(v) == "CFrame" and v or lente.CFrame) end)
						or { { 0, lista(lente.CFrame), "CONSTANT", "AUTO" } }
				else
					-- cámara profesional: la lente cuelga del tripié (paneo, inclinación…): se calcula frame a frame
					local raiz = m:FindFirstChild("Raiz")
					local motores = {}
					for _, j in ipairs(m:GetDescendants()) do if j:IsA("Motor6D") then table.insert(motores, j) end end
					local a, b
					for _, p in ipairs(propias) do
						for _, k in ipairs(p.k or {}) do a = math.min(a or k.f, k.f) b = math.max(b or k.f, k.f) end
					end
					local function lenteEn(f)
						local pr = pistaDe(raiz, "CFrame")
						local rcf = raiz and ((pr and pr:en(f)) or raiz.CFrame) or m:GetPivot()
						local c1 = {}
						for _, j in ipairs(motores) do local pj = pistaDe(j, "C1") c1[j.Name] = (pj and pj:en(f)) or j.C1 end
						local okL, L = pcall(Ca._lenteCalculado, m, rcf, c1)
						return (okL and L) or lente.CFrame
					end
					ks = {}
					if a == nil then
						ks[1] = { 0, lista(lenteEn(0)), "CONSTANT", "AUTO" }
					else
						local todos, firmas = {}, {}
						for f = a, b do
							local L = lista(lenteEn(f))
							table.insert(todos, { f, L, "LINEAR", "AUTO" })
							table.insert(firmas, table.concat(L, ","))
							if (f - a) % 400 == 399 then task.wait() end
						end
						-- sin repetir los frames en que no se mueve
						for i, x in ipairs(todos) do
							if i == 1 or i == #todos or firmas[i] ~= firmas[i - 1] or firmas[i] ~= firmas[i + 1] then table.insert(ks, x) end
						end
					end
				end
				res.claves += #ks + #ft
				table.insert(camB, { n = m.Name, cam = true, t = { 1, 1, 1 }, k = ks, fov = ft })
			end
		end
		local c, v = Ca.cortes(false)
		if c then for _, p in pairs(porInst[c] or {}) do hecho[p] = true end end
		local pC = pistaDe(v, "Value")
		if pC then
			hecho[pC] = true
			cortesB = {}
			for _, k in ipairs(pC.k or {}) do table.insert(cortesB, { k.f, tostring(k.v) }) end
		end
		local act = Ca.activa()
		activaB = act and act.Name or nil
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
	for _, x in ipairs(camB) do table.insert(sueltos, x) end
	for _, p in ipairs(t.pistas) do
		if not hecho[p] then
			local inst = p:objetivo()
			table.insert(res.fuera, ("%s · %s"):format(inst and inst.Name or "?", tostring(p.prop)))
		end
	end
	if t.hayCapas and t:hayCapas() then table.insert(res.fuera, "capas") end
	-- el lugar: Blender guarda lo que animes en la misma carpeta del compañero que los respaldos de esta toma
	local lugar = nil
	pcall(function() lugar = require(script.Parent.Companero).lugar() end)
	return { nombre = tostring(t.nombre), lugar = lugar, lugarNombre = game.Name, fps = t.fps or 60, largo = t.largo or 0, actores = actores, sueltos = sueltos,
		cortes = cortesB, camaraActiva = activaB }, res
end

function BV.mandar(t, op)
	if not t then return false, "Primero abre una toma" end
	local d, res = BV.datos(t, op)
	if #d.actores == 0 and #d.sueltos == 0 then return false, "La toma no tiene personajes ni cosas animadas" end
	if op and op.vivo then d.vivo = true end
	local ok, r = BV.pedir("/toma", d)
	if not ok then return false, r end
	if type(r.resumen) == "table" and r.resumen.conflicto then
		-- el .blend de esta toma tiene trabajo de Blender que rivet no tiene: no se le encimó nada
		BV._mandada = nil
		BV._pendiente = true
		BV._rev = r.rev
		return false, "conflicto_blender"
	end
	BV._rev = r.rev
	BV._mandada = t
	BV._pendiente = nil
	BV._firma = BV.firma(t)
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
		-- placas de los pies (IK): cada clave de la pierna guarda su placa donde quedó en Blender
		-- (el pie de la clave + lo que le faltaba para llegar al IKTarget, si colgaba)
		local okT, TomaP = pcall(function() return require(script.Parent.Toma) end)
		if okT and TomaP and TomaP.cuerpoEn then
			for _, x in ipairs(plan) do
				local mo = not x.raiz and x.pista and TomaP.piernaDe and TomaP.piernaDe(x.pista)
				if mo and x.pista.k then
					local falta, giro, cadera = {}, {}, {}
					for _, q in ipairs((type(d.placas) == "table" and d.placas[mo.Part1.Name]) or {}) do
						if type(q) == "table" and #q >= 4 then
							local fq = math.round(q[1] * esc)
							falta[fq] = Vector3.new(q[2], q[3], q[4])
							if #q >= 13 then
								local okG, g = pcall(CFrame.new, 0, 0, 0, q[5], q[6], q[7], q[8], q[9], q[10], q[11], q[12], q[13])
								if okG then giro[fq] = g.Rotation end
							end
							if #q >= 16 then cadera[fq] = Vector3.new(q[14], q[15], q[16]) end
						end
					end
					for _, k in ipairs(x.pista.k) do
						if k.pie and k.pv == k.v and typeof(k.v) == "CFrame" then
							local okC, hcf, tcf = pcall(TomaP.cuerpoEn, x.pista, mo, k.f)
							if okC and hcf and tcf then
								local pieK = hcf:PointToObjectSpace(tcf * mo.C0 * k.v:Inverse() * Vector3.new(0, -mo.Part1.Size.Y / 2 + 0.1, 0))
								x.pista:ponerPie(k.f, pieK + (falta[k.f] or Vector3.zero), giro[k.f], cadera[k.f])
							end
						end
					end
				end
			end
		end
	end
	if op.sinDeshacer or not Li.conDeshacer then hacer() else Li.conDeshacer("Traer de Blender", pistas, hacer) end
	t.sucia = true
	BV._rev = d.rev
	BV._mandada = t
	-- lo que se acaba de traer ya es lo de Blender: en vivo no se le vuelve a mandar (Blender lo volvía a cargar todo)
	if BV._firmaToma == t and BV.firma then
		local okF, f = pcall(BV.firma, t)
		if okF then BV._firma, BV._firmaPend = f, nil end
	end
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
	-- ya quedaron iguales: en vivo, lo que cambies aquí vuelve a irse solo a Blender
	if BV._mandada == nil then BV._mandada = t end
	BV._pendiente = nil
	return true, total, nombres, sinHueso
end

---------------------------------------------------------------- lo que guardaste en Blender, con Blender cerrado
-- Al guardar el .blend, el addon deja lo de esta toma en la carpeta del compañero (respaldos/<lugar>/<toma>/Blender).
-- El compañero (versión 3) se lo da a rivet: no hace falta tener Blender abierto.
local function companero()
	local m = script.Parent:FindFirstChild("Companero")
	if not m then return nil end
	local ok, Co = pcall(require, m)
	return ok and type(Co) == "table" and Co.con(E) or nil
end
local function vistos()
	local p = plugin()
	local ok, v = pcall(function() return p and p:GetSetting("rivetBlenderVistos") end)
	return ok and type(v) == "table" and v or {}
end
local function claveVisto(Co, t) return Co.lugar() .. "|" .. tostring(t.nombre) end
-- nil, o { archivo, cuando (texto), actores (lista de nombres), datos } si hay algo de Blender que rivet no ha visto
function BV.guardadoBlender(t)
	if not t then return nil end
	local Co = companero()
	if not (Co and Co.codigo()) then return nil end
	local ok, d = Co.pedir("/blender", { lugar = Co.lugar(), toma = tostring(t.nombre) })
	if not (ok and d.hay and type(d.blender) == "table" and type(d.blender.actores) == "table") then return nil end
	if vistos()[claveVisto(Co, t)] == d.archivo then return nil end
	local nombres = {}
	for a in pairs(d.blender.actores) do table.insert(nombres, tostring(a)) end
	table.sort(nombres)
	if #nombres == 0 then return nil end
	local cuando = tonumber(d.blender.cuando)
	return { archivo = d.archivo, cuando = cuando and os.date("%d/%m %H:%M", math.floor(cuando)) or tostring(d.archivo):sub(1, 16),
		actores = nombres, datos = d.blender }
end
function BV.marcarVisto(t, archivo)
	local Co = companero()
	local p = plugin()
	if not (Co and p and t) then return end
	local v = vistos()
	v[claveVisto(Co, t)] = archivo
	pcall(function() p:SetSetting("rivetBlenderVistos", v) end)
end
-- trae lo guardado en Blender a la toma. Antes saca un respaldo de cómo estaba (no se pierde ninguna de las dos)
function BV.traerGuardado(t, g)
	if not (t and g) then return false, "nada" end
	local Co = companero()
	if Co then pcall(Co.respaldar, t, "a mano", true) end
	local total, nombres, sinHueso = 0, {}, {}
	for _, a in ipairs(g.actores) do
		local d = g.datos.actores[a]
		if type(d) == "table" then
			d.actor = d.actor or a
			local ok, n, sh = BV.aplicar(t, d)
			if ok then
				total += n
				table.insert(nombres, a)
				for _, h in ipairs(sh or {}) do table.insert(sinHueso, h) end
			else
				table.insert(sinHueso, a .. " (" .. tostring(n) .. ")")
			end
		end
	end
	BV._mandada = nil -- lo de Blender abierto puede ser otra cosa: en vivo pregunta antes de mandar
	if #nombres == 0 then return false, sinHueso[1] or "ninguno" end
	BV.marcarVisto(t, g.archivo)
	return true, total, nombres, sinHueso
end

-- tomas nuevas hechas en Blender (Nueva toma para rivet…) para este place, que rivet todavía no tiene
local function modeloDe(nombre)
	local x = workspace:FindFirstChild(nombre)
	if x and x:IsA("Model") and x:FindFirstChildWhichIsA("Motor6D", true) then return x end
	for _, d in ipairs(workspace:GetDescendants()) do
		if d:IsA("Model") and d.Name == nombre and d:FindFirstChildWhichIsA("Motor6D", true) then return d end
	end
	return nil
end
BV.modeloDe = modeloDe
function BV.tomasNuevasBlender()
	local Co = companero()
	if not (Co and Co.codigo()) then return {} end
	local ok, d = Co.pedir("/blenderTomas", { lugar = Co.lugar() })
	if not (ok and type(d.tomas) == "table") then return {} end
	local Toma = require(script.Parent.Toma)
	local vs = vistos()
	local out = {}
	for _, x in ipairs(d.tomas) do
		local okB, b = Co.pedir("/blender", { lugar = Co.lugar(), toma = tostring(x.toma) })
		local bl = okB and b.hay and b.blender
		local nombre = type(bl) == "table" and tostring(bl.toma or x.toma) or nil
		if nombre and type(bl.actores) == "table" and not Toma.existe(nombre) and vs[Co.lugar() .. "|" .. nombre] ~= b.archivo then
			local actores, faltan = {}, {}
			for a in pairs(bl.actores) do
				table.insert(actores, tostring(a))
				if not modeloDe(tostring(a)) then table.insert(faltan, tostring(a)) end
			end
			table.sort(actores)
			table.sort(faltan)
			if #actores > 0 then
				local cuando = tonumber(bl.cuando)
				table.insert(out, { nombre = nombre, archivo = b.archivo, datos = bl, actores = actores, faltan = faltan,
					cuando = cuando and os.date("%d/%m %H:%M", math.floor(cuando)) or "" })
			end
		end
		if #out >= 12 then break end
	end
	return out
end
-- crea la toma en rivet con sus personajes (de tu escena, por nombre) y las claves de Blender.
-- elegidos[actor] = modelo, para los que no están con ese nombre (si falta uno y tienes un modelo elegido en Studio, se usa ese)
function BV.crearDesdeBlender(nt, elegidos)
	local Li = E and E.Linea
	if not (Li and nt) then return false, "rivet no está listo" end
	elegidos = elegidos or {}
	local modelos, faltan = {}, {}
	for _, a in ipairs(nt.actores) do
		local m = elegidos[a] or modeloDe(a)
		if m then modelos[a] = m else table.insert(faltan, a) end
	end
	if #faltan == 1 then
		local sel = game:GetService("Selection"):Get()[1]
		local m = sel and (sel:IsA("Model") and sel or sel:FindFirstAncestorWhichIsA("Model"))
		if m and m:FindFirstChildWhichIsA("Motor6D", true) then modelos[faltan[1]] = m faltan = {} end
	end
	if #faltan > 0 then return false, "faltan", faltan end
	-- la toma que tenías abierta y sin guardar se queda como copia "(sin guardar)" (no se pierde)
	if Li.sinGuardar and Li.sinGuardar() and Li.copiaRecuperacion then pcall(Li.copiaRecuperacion) end
	local t, err = Li.nuevaToma(nt.nombre, { fps = tonumber(nt.datos.fps) or 60, largo = tonumber(nt.datos.largo) or 120 })
	if not t then return false, err end
	local total = 0
	for _, a in ipairs(nt.actores) do
		local m = modelos[a]
		Li.agregarActor(m)
		local d = nt.datos.actores[a]
		d.actor = d.actor or a
		local ok, n = BV.aplicar(t, d, { modelo = m, sinDeshacer = true })
		if ok then total += n end
	end
	BV._mandada = nil
	pcall(Li.guardarToma)
	BV.marcarVisto(t, nt.archivo)
	return true, total
end

---------------------------------------------------------------- en vivo (para los dos lados)
-- Una "firma" de todas las claves de la toma: cambia con cualquier clave nueva, movida, borrada o deshecha.
function BV.firma(t)
	local partes = {}
	local n = 0
	for _, p in ipairs(t and t.pistas or {}) do
		local ks = p.k or {}
		table.insert(partes, tostring(p.prop) .. "#" .. #ks)
		for _, k in ipairs(ks) do
			table.insert(partes, tostring(k.f))
			table.insert(partes, tostring(k.v))
			if type(k.e) == "table" then table.insert(partes, tostring(k.e.t) .. tostring(k.e.d)) end
			n += 1
			if n % 400 == 0 then task.wait() end
		end
	end
	return table.concat(partes, "|")
end

-- La pose que se ve ahorita en Blender (aunque no tenga clave), puesta en los personajes de la toma.
-- Solo mueve los motores (como cuando cambias de frame): no pone claves ni cuenta como Ctrl+Z.
function BV.ponerPose(t, d)
	local puestos = 0
	for _, a in ipairs(d.actores or {}) do
		local m
		for _, x in ipairs(t.actores or {}) do
			if typeof(x.modelo) == "Instance" and x.modelo.Name == a.actor then m = x.modelo break end
		end
		if m and m.Parent then
			local usados, mots = {}, {}
			for _, mo in ipairs(motoresDe(m)) do
				local n, k = mo.Part1.Name, 1
				while usados[n] do k += 1 n = mo.Part1.Name .. "." .. k end
				usados[n] = true
				mots[n] = mo
			end
			for h, v in pairs(a.huesos or {}) do
				local mo, key = mots[h], deLista(v)
				if mo and key then
					local c1 = (deLista(a.c1 and a.c1[h]) or original(mo)) * key:Inverse()
					if not mo.C1:FuzzyEq(c1, 1e-4) then
						mo.C1 = c1
						puestos += 1
					end
				end
			end
			local hrp = m:FindFirstChild("HumanoidRootPart") or m.PrimaryPart
			local r = deLista(a.raiz)
			if hrp and r and hrp.Anchored and not hrp.CFrame:FuzzyEq(r, 1e-3) then
				hrp.CFrame = r
				puestos += 1
			end
			-- placas de los pies (IK) de ahorita en Blender: mientras mueves el IKTarget allá, la placa de rivet va
			-- con él (antes se quedaba pegada al pie hasta que soltabas y llegaban las claves)
			local Li = E and E.Linea
			local f = Li and Li.frame and Li.frame()
			if hrp and f and E.placasIK and type(a.placas) == "table" then
				-- dónde queda cada parte con los motores de ahorita (en Studio sin Play las partes no siempre
				-- se han movido todavía)
				local porParte = {}
				for _, mo in pairs(mots) do porParte[mo.Part1] = mo end
				local function mundo(pt, n)
					if pt == hrp or n > 12 then return pt.CFrame end
					local mo = porParte[pt]
					if not (mo and mo.Part0) then return pt.CFrame end
					return mundo(mo.Part0, n + 1) * mo.C0 * mo.C1:Inverse()
				end
				for _, mo in pairs(mots) do
					local p1 = mo.Part1
					local q = p1 and a.placas[p1.Name]
					if type(q) == "table" and #q >= 15 and (not E.placaFija or E.placaFija(m, mo)) then
						local okG, g = pcall(CFrame.new, 0, 0, 0, q[4], q[5], q[6], q[7], q[8], q[9], q[10], q[11], q[12])
						local pie = hrp.CFrame:PointToObjectSpace(mundo(p1, 0) * Vector3.new(0, -p1.Size.Y / 2 + 0.1, 0))
						local cad = Vector3.new(q[13], q[14], q[15])
						E.placasIK[mo] = { f = f, pos = pie + Vector3.new(q[1], q[2], q[3]), giro = okG and g.Rotation or nil,
							cad = cad.Magnitude > 1e-4 and cad or nil, c1 = mo.C1 }
						puestos += 1
					end
				end
			end
		end
	end
	return puestos
end

-- La pose que se ve ahorita en rivet (los motores como están), para enseñarla en Blender sin poner claves.
-- Regresa los datos y una firma corta para saber si cambió.
function BV.leerPose(t)
	local actores, partes = {}, {}
	for _, x in ipairs(t and t.actores or {}) do
		local m = x.modelo
		if typeof(m) == "Instance" and m:IsA("Model") and m.Parent then
			local usados, huesos, c1s = {}, {}, {}
			for _, mo in ipairs(motoresDe(m)) do
				local n, k = mo.Part1.Name, 1
				while usados[n] do k += 1 n = mo.Part1.Name .. "." .. k end
				usados[n] = true
				local c1r = original(mo)
				huesos[n] = lista(mo.C1:Inverse() * c1r)
				c1s[n] = lista(c1r)
				table.insert(partes, n .. table.concat(huesos[n], ","))
			end
			local hrp = m:FindFirstChild("HumanoidRootPart") or m.PrimaryPart
			local raiz = hrp and lista(hrp.CFrame) or nil
			if raiz then table.insert(partes, table.concat(raiz, ",")) end
			-- placas de los pies (IK) de ahorita: mientras mueves la placa en rivet, el IKTarget de Blender va con
			-- ella (antes Blender lo ponía en el pie, y si la pierna ya iba estirada ni se enteraba del cambio).
			-- Igual que en las claves: cuánto le falta al pie, cómo está girada y la cadera movida (espacio del HRP)
			local placas
			local Ed = E and E.Edicion
			if hrp and Ed and Ed.placaMundo then
				for _, mo in ipairs(motoresDe(m)) do
					local p1 = mo.Part1
					if p1 and (p1.Name == "Left Leg" or p1.Name == "Right Leg") and (not E.placaFija or E.placaFija(m, mo)) then
						local okP, w, gw, cd = pcall(Ed.placaMundo, mo)
						if okP and typeof(w) == "Vector3" then
							local pie = hrp.CFrame:PointToObjectSpace(p1.CFrame * Vector3.new(0, -p1.Size.Y / 2 + 0.1, 0))
							local d = hrp.CFrame:PointToObjectSpace(w) - pie
							if d.Magnitude <= 0.05 then d = Vector3.zero end
							local g = typeof(gw) == "CFrame" and (hrp.CFrame.Rotation:Inverse() * gw) or CFrame.identity
							local _, _, _, r00, r01, r02, r10, r11, r12, r20, r21, r22 = g:GetComponents()
							local c = typeof(cd) == "Vector3" and hrp.CFrame:VectorToObjectSpace(cd) or Vector3.zero
							local q = { d.X, d.Y, d.Z, r00, r01, r02, r10, r11, r12, r20, r21, r22, c.X, c.Y, c.Z }
							for i2, v in ipairs(q) do q[i2] = math.round(v * 1e4) / 1e4 end
							placas = placas or {}
							placas[p1.Name] = q
							table.insert(partes, p1.Name .. "P" .. table.concat(q, ","))
						end
					end
				end
			end
			table.insert(actores, { actor = m.Name, huesos = huesos, c1 = c1s, raiz = raiz, placas = placas })
		end
	end
	return { actores = actores }, table.concat(partes, "|")
end

-- En vivo (con el addon nuevo, unas 15 veces por segundo; con el viejo, cada medio segundo):
--  · si cambió alguna clave en Blender, la trae (cada vez es un Ctrl+Z en rivet);
--  · mientras mueves algo en rivet, Blender enseña esa pose al momento (sin claves); cuando sueltas, se
--    manda la toma (las claves) a la misma acción;
--  · la pose que ves en Blender (aunque no tenga clave) se ve igual en rivet, y el frame va juntito:
--    si cambias de frame en Blender, rivet lo sigue; si lo cambias en rivet, Blender lo sigue;
--  · si reproduces en rivet, Blender va reproduciendo junto (y al revés).
-- Lo que llega de un lado no se regresa al otro: después de traer se anota la firma de rivet, y después de
-- mandar se anota la huella de Blender. Si los dos cambian a la vez, gana Blender (lo de rivet se deshace con Ctrl+Z).
-- alTraer(ok, total|motivo, nombres) avisa lo que llegó; alMandar(ok, res|motivo) lo que se fue.
BV.PASO = 0.066
BV.QUIETO = 0.25 -- cuánto tiempo sin cambios en rivet antes de mandar las claves
-- Blender sigue a rivet (addon 1.7): al apagar en vivo, cerrar la toma o cerrar rivet, Blender bloquea los personajes
-- (para no moverlos por accidente). Al volver, si en Blender algo cambió sin rivet, nada se sincroniza solo: rivet avisa
-- (alAviso) y esperas a que elijas Traer de Blender o Mandar a Blender. Si cambias de toma en rivet, Blender cambia a esa.
local function nombreToma(t) return t and tostring(t.nombre) or "" end
-- ¿Blender tiene algo más nuevo que lo que rivet tiene guardado? sinc = cuándo quedaron iguales por última vez
-- (addon 1.11.9). Si la toma abierta se guardó antes de eso y no tiene cambios, lo bueno está en Blender:
-- pasa al recargar el plugin o al volver después de un cierre sin guardar.
function BV.blenderMasNuevo(t, sinc)
	sinc = tonumber(sinc)
	if not (t and sinc and sinc > 0) or t.sucia == true then return false end
	local mod
	pcall(function()
		local raiz = game:GetService("ServerStorage"):FindFirstChild("rivet_tomas")
		for _, f in ipairs(raiz and raiz:GetDescendants() or {}) do
			if f:IsA("Folder") and f.Name == t.nombre and f:GetAttribute("Modificada") then mod = f:GetAttribute("Modificada") break end
		end
	end)
	return mod ~= nil and mod < sinc - 5
end
function BV.avisarCierre(t, motivo)
	task.spawn(function() BV.pedir("/estado", { vivo = false, toma = nombreToma(t), motivo = motivo }) end)
end
function BV.vivo(si, alTraer, alMandar, alAviso)
	local estaba = BV._vivo
	BV._vivoId = (BV._vivoId or 0) + 1
	BV._vivo = si and true or false
	if not si then
		if estaba then BV.avisarCierre(nil, "en vivo apagado") end
		return
	end
	local id = BV._vivoId
	BV._firma, BV._firmaToma, BV._firmaPend = nil, nil, nil
	local function aviso(txt) if alAviso then pcall(alAviso, txt) end end
	task.spawn(function()
		local fallos = 0
		local version = nil
		local abierto, tomaAvisada, habiaToma = false, nil, false
		local tomaSucia, sucia0 = nil, false
		local guardadas0 = (E and E.Linea and E.Linea.guardadas) or 0
		-- rivet "abre" Blender: desbloquea, y si hubo cambios allá sin rivet, no se manda nada encima
		local function abrirBlender(t)
			local okE, e = BV.pedir("/estado", { vivo = true, toma = nombreToma(t) })
			abierto = true
			if okE and (e.cambios or BV.blenderMasNuevo(t, e.sinc)) and not t.sucia then
				-- rivet no tiene nada tuyo sin guardar: no hay nada que perder aquí, se trae lo de Blender
				-- (y se puede deshacer con el deshacer de rivet)
				local okT, n = BV.traerTodo(t)
				if okT then
					BV._firma, BV._firmaPend = BV.firma(t), nil
					aviso(e.cambios and ("Blender tenía cambios de las %s hechos sin rivet: ya los traje (%d claves). Si no los querías, deshaz."):format(tostring(e.cambios), tonumber(n) or 0)
						or ("Blender tenía lo más nuevo de esta toma: ya lo traje (%d claves). Si no lo querías, deshaz."):format(tonumber(n) or 0))
					return
				end
			end
			if okE and e.cambios then
				BV._mandada = nil
				BV._rev = nil
				BV._pendiente = true
				aviso(("Blender tiene cambios de las %s hechos sin rivet. No se juntó nada: elige <b>Traer de Blender</b> para quedarte con los de Blender, o <b>Mandar a Blender</b> para usar los de rivet."):format(tostring(e.cambios)))
			end
		end
		local ultB, ultS, ultPose = nil, nil, nil
		local ultVer, verHasta = nil, 0
		local cambioEn = nil
		local ultReloj = 0
		local repS0, fS0Rep = false, nil
		BV._repB, BV._saltoB = nil, nil
		while BV._vivo and BV._vivoId == id do
			local conPose = version and version >= 3
			task.wait(conPose and BV.PASO or 0.25)
			if not (BV._vivo and BV._vivoId == id) then break end
			local Li = E and E.Linea
			local t = Li and Li.toma and Li.toma()
			local reproduce = Li and Li.reproduciendo and Li.reproduciendo()
			-- play y pausa juntos (con conexión directa, addon 1.9.5): cada uno reproduce a su ritmo y lo que
			-- le das en uno (play, pausa, regresar al inicio) le pasa al otro. Sin conexión directa, como antes.
			local sincPlay = t and conPose and BV.wsListo() and (BV._wsVersion or 0) >= 8 and Li.tocar and Li.pausa and Li.frame and Li.irA
			if sincPlay then
				local fps = Li.fps and Li.fps() or 60
				local esc = fps / (BV._fpsB or fps)
				local rB = BV._repB
				BV._repB = nil
				if rB then
					if rB.si then
						-- le diste play en Blender: Blender manda. rivet NO reproduce por su cuenta (cada uno con su
						-- propio rango se peleaban: rivet daba la vuelta en su última clave, Blender seguía y el
						-- cabezal rebotaba); rivet solo va al frame que Blender le dice
						if reproduce then pcall(Li.pausa) end
						if rB.frame then pcall(Li.irA, math.round(rB.frame * esc)) end
						BV._sigueBlender = true
					else
						BV._sigueBlender = nil
						if reproduce then pcall(Li.pausa) end
						if rB.frame then pcall(Li.irA, math.round(rB.frame * esc)) end
					end
					reproduce = Li.reproduciendo()
					repS0, fS0Rep = reproduce, nil
					ultB, ultS, ultPose = nil, nil, nil
					BV._wsCambio = true
				elseif (reproduce and true or false) ~= repS0 then
					BV._sigueBlender = nil
					-- le diste play o pausa en rivet
					repS0 = reproduce and true or false
					BV.wsMandar({ tipo = "reproducir", si = repS0, frame = math.round((Li.frame() or 0) / esc) })
					ultB, ultS, ultPose = nil, nil, nil
					BV._wsCambio = true
				end
				local sB = BV._saltoB
				BV._saltoB = nil
				if reproduce then
					if sB then
						local destino = math.round(sB * esc)
						if not (BV._saltoSinc and math.abs((Li.frame() or 0) - destino) <= 3 * esc) then
							pcall(Li.irA, destino)
						end
						BV._saltoSinc = nil
						fS0Rep = Li.frame()
					else
						local fS = Li.frame() or 0
						if fS0Rep and (fS < fS0Rep or fS - fS0Rep > 30) then
							-- regresaste al inicio (u otro frame) en rivet mientras se reproduce
							BV.wsMandar({ tipo = "salto", frame = math.round(fS / esc) })
						end
						fS0Rep = fS
					end
				else
					fS0Rep = nil
				end
			end
			-- guardaste en rivet: también se guarda el .blend de esa toma (addon 1.8)
			local sucia = t and t.sucia == true or false
			-- (también si le diste Guardar sin cambios en rivet: Blender pudo tener cambios suyos)
			local guardadas = (Li and Li.guardadas) or 0
			local guardaste = guardadas ~= guardadas0
			guardadas0 = guardadas
			if t and t == tomaSucia and ((sucia0 and not sucia) or guardaste) and version and version >= 6 then
				if BV._guardadoDesdeBlender then
					BV._guardadoDesdeBlender = nil -- lo guardó Blender: no se le pide que vuelva a guardar
				else
					local nt = nombreToma(t)
					task.spawn(function() BV.pedir("/guardar", { toma = nt }) end)
				end
			end
			tomaSucia, sucia0 = t, sucia
			if habiaToma and not t then
				-- cerraste la toma: Blender bloquea hasta que abras otra
				BV.avisarCierre(nil, "toma cerrada")
				abierto = false
			end
			habiaToma = t ~= nil
			if t and reproduce then
				-- reproduciendo en rivet: Blender va al mismo frame (sin preguntarle nada más)
				if conPose and not sincPlay and Li.frame and ultS ~= Li.frame() then
					local fps = Li.fps and Li.fps() or 60
					local fS = Li.frame() or 0
					ultS = fS
					ultB = math.round(fS * (BV._fpsB or fps) / fps)
					local ok = BV.pedir("/frame", { frame = ultB })
					fallos = ok and 0 or fallos + 1
				end
				ultPose = nil
				verHasta = os.clock() + 0.4
			elseif t and (conPose or os.clock() - ultReloj >= 0.5) then
				ultReloj = os.clock()
				if version == nil then
					local okH, info = BV.pedir("/hola")
					version = okH and tonumber(info.version) or 1
					conPose = version >= 3
				end
				if version >= 5 and not abierto then abrirBlender(t) end
				if BV._firmaToma ~= t then
					local otra = BV._firmaToma ~= nil
					BV._firmaToma, BV._firma, BV._firmaPend = t, BV.firma(t), nil
					ultB, ultS, ultPose, ultVer = nil, nil, nil, nil
					-- abriste otra toma en rivet: si ya venías mandando, Blender cambia a esta (la otra se queda guardada allá)
					if version >= 5 and otra and BV._mandada ~= nil and BV._mandada ~= t then
						local okM, res = BV.mandar(t, { vivo = true })
						if alMandar then pcall(alMandar, okM, res) end
						if okM then aviso(("Blender cambió a la toma «%s»"):format(nombreToma(t))) end
					end
				end
				-- lo que se mueve en rivet se ve en Blender al momento (versión 4 del addon)
				local fS0 = Li.frame and Li.frame() or 0
				if version >= 4 and BV._mandada == t and ultS == fS0 then
					local datos, firmaVer = BV.leerPose(t)
					if ultVer ~= nil and firmaVer ~= ultVer then
						BV.pedir("/ver", datos)
						verHasta = os.clock() + 0.5
					end
					ultVer = firmaVer
				else
					ultVer = nil
				end
				-- con WebSocket (addon 1.9) Blender avisa cuando algo cambia: mientras no avise, no se le pregunta
				-- (solo una vez cada 1.5 s, para que sepa que rivet sigue ahí)
				local ok, r
				local r0 = BV._ultR
				if conPose and r0 and BV.wsListo() and not BV._wsCambio and os.clock() - (BV._ultREn or 0) < 1.5 then
					ok, r = true, { rev = BV._rev or r0.rev, frame = ultB or r0.frame, fps = r0.fps, toma = r0.toma, sintetico = true }
				else
					BV._wsCambio = false
					ok, r = BV.pedir(conPose and "/pose" or "/rev")
					if ok then BV._ultR, BV._ultREn = r, os.clock() else BV._ultR = nil end
				end
				-- Blender se bloqueó (rivet tardó en contestar): se vuelve a abrir, y se revisa si cambió algo
				if ok and r.cerrado then abrirBlender(t) end
				-- Blender tiene otra toma: no se trae nada a esta (se mezclarían) hasta que la mandes
				local otraToma = ok and type(r.toma) == "string" and r.toma ~= "" and r.toma ~= nombreToma(t) and BV._mandada ~= t
				if otraToma then
					if tomaAvisada ~= t then
						tomaAvisada = t
						aviso(("Blender tiene la toma «%s». Para pasar esta, dale <b>Mandar a Blender</b>."):format(r.toma))
					end
					BV._rev = r.rev
					fallos = 0
				elseif ok then
					fallos = 0
					if BV._pendiente then
						-- esperando a que elijas Traer o Mandar: no se trae nada solo. Si sigues moviendo cosas en
						-- Blender, se te recuerda (cada 15 s como mucho) por qué no llegan
						if BV._rev ~= nil and r.rev ~= BV._rev and os.clock() - (BV._recordoEn or -99) >= 15 then
							BV._recordoEn = os.clock()
							aviso("Lo que haces en Blender <b>no llega</b> todavía: rivet espera que elijas en <b>Entregar › Blender en vivo</b>: <b>Traer de Blender</b> (te quedas con lo de Blender) o <b>Mandar a Blender</b> (con lo de rivet).")
						end
						BV._rev = r.rev
					elseif BV._rev ~= nil and r.rev ~= BV._rev then
						local antes = BV._rev
						local okT, a, b = BV.traerTodo(t)
						-- si no se pudo traer, no lo vuelve a intentar cada vez con lo mismo
						if BV._rev == antes then BV._rev = r.rev end
						BV._firma, BV._firmaPend, cambioEn = BV.firma(t), nil, nil
						ultVer = nil
						if alTraer then pcall(alTraer, okT, a, b) end
					elseif BV._rev == nil then
						BV._rev = r.rev
					elseif version >= 2 and BV._mandada == t then
						local f = BV.firma(t)
						if f ~= BV._firma then
							-- espera a que dejes de mover (un ratito sin cambios) para no mandar a medias
							if BV._firmaPend ~= f then
								BV._firmaPend, cambioEn = f, os.clock()
							elseif os.clock() - (cambioEn or 0) >= BV.QUIETO then
								local okM, res = BV.mandar(t, { vivo = true })
								BV._firmaPend, cambioEn = nil, nil
								if not okM then BV._firma = f end
								verHasta = os.clock() + 0.5
								if alMandar then pcall(alMandar, okM, res) end
							end
						end
					end
					if conPose and Li.frame and Li.irA then
						local fps = Li.fps and Li.fps() or 60
						BV._fpsB = (tonumber(r.fps) and r.fps > 0) and r.fps or fps
						local esc = fps / BV._fpsB
						local fB = tonumber(r.frame) or 0
						local fS = Li.frame() or 0
						if ultB == nil then
							ultB, ultS = fB, fS
						elseif fB ~= ultB then
							-- cambiaste de frame en Blender (o le diste play allá): rivet lo sigue
							ultB = fB
							ultS = math.round(fB * esc)
							if fS ~= ultS then pcall(Li.irA, ultS) end
							ultPose, ultVer = nil, nil
						elseif fS ~= ultS then
							-- cambiaste de frame en rivet: Blender lo sigue
							ultS = fS
							ultB = math.round(fS / esc)
							BV.pedir("/frame", { frame = ultB })
							ultPose, ultVer = nil, nil
						end
						-- la pose de Blender, si cambió desde la última vez (y no es la que rivet le acaba de mandar)
						local okJ, firmaPose = pcall(HttpService.JSONEncode, HttpService, r.actores or {})
						if okJ and not r.sintetico and firmaPose ~= ultPose and ultB == fB then
							ultPose = firmaPose
							if os.clock() >= verHasta then
								pcall(BV.ponerPose, t, r)
								ultVer = nil
							end
						end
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
function BV.dosLados()
	local ok, info = BV.pedir("/hola")
	return ok and tonumber(info.version) and tonumber(info.version) >= 2 or false
end
function BV.conPose()
	local ok, info = BV.pedir("/hola")
	return ok and tonumber(info.version) and tonumber(info.version) >= 3 or false
end
function BV.enVivo() return BV._vivo == true end

---------------------------------------------------------------- WebSocket: Blender le habla a rivet (addon 1.9)
-- rivet abre UNA conexión a Blender (mismo 127.0.0.1:34875, así no hay permiso nuevo) y la deja abierta:
--   · Blender avisa al momento cuando algo cambia (en vivo ya no se le pregunta a cada rato).
--   · rivet le cuenta qué toma tiene abierta (aunque no esté guardada), y Blender puede pedir
--     "trabajemos en vivo con esta toma": rivet pregunta quién manda (BV.alAbrirBlender).
-- Si Studio no deja (versión vieja), todo sigue como antes, preguntando.
BV.WS_URL = "ws://127.0.0.1:" .. BV.PUERTO .. "/ws"
BV._wsListo = false
BV._wsCambio = false
BV._aparte = {} -- tomas que dejaste trabajando aparte en Blender: al abrirlas aquí traen lo que guardaste allá
function BV.wsListo() return BV._wsListo == true and BV._ws ~= nil end
-- por qué no hay conexión directa (sale en Entregar › Blender en vivo; en el Output solo una vez por motivo)
function BV.wsMotivo(txt)
	BV._wsNo = txt
	BV._wsAvisados = BV._wsAvisados or {}
	if not BV._wsAvisados[txt] then
		BV._wsAvisados[txt] = true
		warn("[rivet] conexión directa con Blender: " .. txt)
	end
end
local function wsCerrar()
	local c = BV._ws
	BV._ws, BV._wsListo, BV._wsMandado = nil, false, nil
	if c then pcall(function() c:Close() end) end
end
function BV.wsMandar(m)
	local c = BV._ws
	if not (c and BV._wsListo) then return false end
	return (pcall(function() c:Send(HttpService:JSONEncode(m)) end))
end
function BV.infoRivet()
	local Li = E and E.Linea
	local t = Li and Li.toma and Li.toma()
	local lugar = nil
	pcall(function() lugar = require(script.Parent.Companero).lugar() end)
	-- qué cámara se ve al reproducir: en rivet (Ver por la cámara) y/o en Blender (vista de cámara)
	local cfg = E and type(E.cfg) == "table" and E.cfg or {}
	return { toma = t and nombreToma(t) or nil, sucia = t and t.sucia == true or false, vivo = BV._vivo == true, lugar = lugar, lugarNombre = game.Name,
		camRivet = cfg.rivetVerAuto ~= false, camBlender = cfg.rivetCamaraBlender == true }
end
local function wsMensaje(txt)
	local ok, m = pcall(HttpService.JSONDecode, HttpService, txt)
	if not ok or type(m) ~= "table" then return end
	if m.tipo == "listo" then
		BV._wsListo = true
		BV._wsNo = nil
		BV._wsMandado = nil
		if BV.alConectar then task.spawn(BV.alConectar) end
	elseif m.tipo == "guardado" then
		-- guardaste en Blender estando en vivo: rivet también guarda la toma
		if BV.alGuardadoBlender then task.spawn(BV.alGuardadoBlender, m) end
	elseif m.tipo == "cambio" then
		BV._wsCambio = true
	elseif m.tipo == "camara" then
		-- elegiste en Blender qué cámara se ve al reproducir: rivet lo guarda igual
		local function guardar(k, v) if E and E.guardar then E.guardar(k, v) elseif E and type(E.cfg) == "table" then E.cfg[k] = v end end
		guardar("rivetVerAuto", m.rivet == true)
		guardar("rivetCamaraBlender", m.blender == true)
	elseif m.tipo == "reproduce" then
		-- le diste play o pausa en Blender (addon 1.9.5)
		BV._repB = { si = m.si == true, frame = tonumber(m.frame) }
	elseif m.tipo == "salto" then
		-- regresaste al inicio (u otro frame) en Blender mientras se reproduce
		BV._saltoB = tonumber(m.frame)
		BV._saltoSinc = m.sinc == true -- solo para ir parejos (addon 1.10.4): se corrige si se separaron
	elseif m.tipo == "abrir" then
		if BV.alAbrirBlender then task.spawn(BV.alAbrirBlender, m) end
	elseif m.tipo == "abiertaEnBlender" then
		-- abriste en Blender una toma que rivet no tiene abierta: rivet pregunta si la abre o la dejas aparte
		if BV.alAbiertaEnBlender then task.spawn(BV.alAbiertaEnBlender, m) end
	elseif m.tipo == "adios" then
		wsCerrar()
	end
end
-- se queda prendido mientras sigue() sea true (la ventana de rivet abierta)
function BV.wsConectar(sigue)
	BV._wsId = (BV._wsId or 0) + 1
	local id = BV._wsId
	task.spawn(function()
		local proximo = 0
		while BV._wsId == id and sigue() do
			task.wait(0.5)
			if not (BV._wsId == id and sigue()) then break end
			if BV._ws == nil and os.clock() >= proximo and BV.codigo() then
				proximo = os.clock() + 5
				-- primero se pregunta si hay Blender con addon 1.9 (así no se intenta conectar a la nada)
				local okH, info = BV.pedir("/hola")
				BV._wsVersion = okH and tonumber(info.version) or nil
				if okH and (tonumber(info.version) or 0) >= 7 then
					local okC, c = pcall(function()
						return HttpService:CreateWebStreamClient(Enum.WebStreamClientType.WebSocket, { Url = BV.WS_URL })
					end)
					if not okC then
						proximo = os.clock() + 120 -- Studio no lo deja: se sigue como antes, preguntando
						BV.wsMotivo("Studio no la dejó abrir: " .. tostring(c))
					else
						BV._ws = c
						c.Opened:Connect(function()
							if BV._ws ~= c then return end
							pcall(function()
								c:Send(HttpService:JSONEncode({ tipo = "hola", codigo = BV.codigo(), rivet = BV.infoRivet() }))
							end)
						end)
						c.MessageReceived:Connect(function(txt) if BV._ws == c then wsMensaje(txt) end end)
						c.Error:Connect(function(codigo, msg)
							if BV._ws == c then
								BV.wsMotivo(("error %s: %s"):format(tostring(codigo), tostring(msg)))
								wsCerrar()
							end
						end)
						c.Closed:Connect(function() if BV._ws == c then BV._ws, BV._wsListo = nil, false end end)
						-- si no se abre en 5 s, se cierra y se vuelve a intentar
						task.delay(5, function()
							if BV._ws == c and not BV._wsListo then
								BV.wsMotivo("no contestó (estado " .. tostring(c.ConnectionState) .. ")")
								wsCerrar()
							end
						end)
					end
				end
			elseif BV.wsListo() then
				-- rivet le cuenta a Blender qué toma tiene (solo cuando cambia)
				local okI, txt = pcall(HttpService.JSONEncode, HttpService, BV.infoRivet())
				if okI and txt ~= BV._wsMandado then
					local m = BV.infoRivet()
					m.tipo = "rivet"
					if BV.wsMandar(m) then BV._wsMandado = txt end
				end
			end
		end
		if BV._wsId == id then wsCerrar() end
	end)
end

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
		-- su descanso y su largo, para la malla de verdad y el IK de cadena
		mo:SetAttribute("rivetC1", mo.C1)
		p:SetAttribute("rivetLargo", largo)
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
	inf.caras = BV.carasDe(d.shape_keys)
	if #inf.caras.mal > 0 then
		local l = {}
		for i = 1, math.min(4, #inf.caras.mal) do l[i] = inf.caras.mal[i] end
		table.insert(inf.fuera, ("%d caras (shape keys) sin nombre de Roblox: %s%s"):format(#inf.caras.mal, table.concat(l, ", "), #inf.caras.mal > 4 and "…" or ""))
	end
	inf.modelo = m
	inf.motorDe = motorDe
	inf.parteDe = parteDe
	if rec then ChangeHistoryService:FinishRecording(rec, Enum.FinishRecordingOperation.Commit) end
	return m, inf
end

-- shape keys: Roblox solo las usa en cabezas dinámicas y con los nombres de sus controles de cara (FaceControls).
-- Regresa { bien = {nombres de Roblox}, mal = {nombres que hay que cambiar} }
function BV.carasDe(lista)
	local validos = {}
	local okC, Ca = pcall(function() return require(script.Parent:FindFirstChild("Cara")) end)
	if okC and type(Ca) == "table" then
		for _, g in ipairs(Ca.GRUPOS or {}) do
			for _, c in ipairs(g.controles or {}) do if type(c[1]) == "string" then validos[c[1]:lower()] = c[1] end end
		end
	end
	local bien, mal, visto = {}, {}, {}
	for _, k in ipairs(lista or {}) do
		local n = tostring(k.nombre or "")
		if n ~= "" and not visto[n] then
			visto[n] = true
			if validos[n:lower()] then table.insert(bien, validos[n:lower()]) else table.insert(mal, n) end
		end
	end
	return { bien = bien, mal = mal }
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
		for _, dr in ipairs(d.drivers or {}) do table.insert(fuera, tostring(dr.hueso or dr.ruta) .. " · driver") end
		return hechas, fuera
	end
	local function parte(objetivo, sub)
		if sub and sub ~= "" then return inf.parteDe[sub] end
		return nil
	end
	local papaDe, porNombre = {}, {}
	for _, h in ipairs(d.huesos or {}) do papaDe[h.n] = h.papa porNombre[h.n] = h end
	for _, c in ipairs(d.restricciones or {}) do
		local mo = inf.motorDe[c.hueso]
		local ok, r = false, nil
		if c.apagada then
			table.insert(fuera, nombreR(c) .. " (apagada)")
		elseif not mo then
			table.insert(fuera, nombreR(c))
		elseif c.tipo == "IK" and parte(c.objetivo, c.sub) then
			-- la cadena: el hueso del IK y sus papás (cadena 0 = hasta la raíz)
			local mots, nombre = {}, c.hueso
			local largo = (c.cadena and c.cadena > 0) and c.cadena or 12
			while nombre and inf.motorDe[nombre] and #mots < largo do
				table.insert(mots, 1, inf.motorDe[nombre])
				nombre = papaDe[nombre]
			end
			local h = porNombre[c.hueso]
			local L = h and tonumber(h.largo) or 1
			local punta = (mo.C1 * CFrame.new(0, 0, L)).Position -- la cola del hueso (en Studio va por +Z de su marco)
			if #mots >= 2 then
				ok, r = pcall(Rs.cadena, m, mots, parte(c.objetivo, c.sub), { punta = punta })
			else
				ok, r = pcall(Rs.alcanzar, m, mo, parte(c.objetivo, c.sub))
			end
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
			table.insert(fuera, nombreR(c))
		end
	end
	-- drivers sencillos (el addon ya los dejó como fórmula de rivet, en los ejes del hueso)
	for _, dr in ipairs(d.drivers or {}) do
		local x = dr.rivet
		local mo = x and inf.motorDe[x.hueso]
		local src = x and inf.parteDe[x.fuente]
		local ok, r = false, nil
		if mo and src then
			ok, r = pcall(Rs.formula, m, mo, { expr = x.expr, fuente = src, cantidad = x.cantidad, destino = "giro", eje = x.eje, propios = true })
		end
		if ok and r then
			table.insert(hechas, x.hueso .. " · driver")
		else
			table.insert(fuera, tostring(dr.hueso or dr.ruta) .. " · driver" .. (dr.motivo and (" (" .. dr.motivo .. ")") or ""))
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

---------------------------------------------------------------- tu malla de verdad sobre el rig
-- En Blender: rivet › Exportar malla para Studio (un .fbx). En Studio: Import 3D. Esa malla trae Bones que se llaman
-- igual que las partes del rig: aquí se alinea sola (tamaño, giro y lugar) y cada Bone sigue a su parte.
-- El rig queda invisible (lo sigues agarrando igual); todo se quita con BV.mallaQuitar.
BV.vinculosMalla = {}
local function c1Descanso(mo)
	local c = mo:GetAttribute("rivetC1")
	if typeof(c) == "CFrame" then return c end
	local Li = E and E.Linea
	local ok, v = pcall(function() return Li and Li.poseOriginal and Li.poseOriginal(mo, "C1") end)
	if ok and typeof(v) == "CFrame" then return v end
	return mo.C1
end
local function motoresPorNombre(rig)
	local t = {}
	for _, d in ipairs(rig:GetDescendants()) do
		if d:IsA("Motor6D") and d.Part1 and d.Part0 and not t[d.Part1.Name] then t[d.Part1.Name] = d end
	end
	return t
end
-- dónde está cada parte del rig según sus motores (en descanso, o como está ahora)
local function mundoRig(rig, descanso)
	local motDe = {}
	for _, d in ipairs(rig:GetDescendants()) do if d:IsA("Motor6D") and d.Part1 and d.Part0 then motDe[d.Part1] = d end end
	local memo = {}
	local function w(p, n)
		if memo[p] then return memo[p] end
		local mo = motDe[p]
		local r
		if not mo or (n or 0) > 64 then
			r = p.CFrame
		else
			local c1 = descanso and c1Descanso(mo) or mo.C1
			r = w(mo.Part0, (n or 0) + 1) * mo.C0 * (descanso and CFrame.identity or mo.Transform) * c1:Inverse()
		end
		memo[p] = r
		return r
	end
	return w, motDe
end
-- los 24 giros de 90° (la malla puede llegar volteada según cómo se importó)
local GIROS = {}
do
	local ejes = { Vector3.xAxis, Vector3.yAxis, Vector3.zAxis, -Vector3.xAxis, -Vector3.yAxis, -Vector3.zAxis }
	for _, a in ipairs(ejes) do
		for _, b in ipairs(ejes) do
			if math.abs(a:Dot(b)) < 0.5 then table.insert(GIROS, CFrame.fromMatrix(Vector3.zero, a, b, a:Cross(b))) end
		end
	end
	table.sort(GIROS, function(x, y) return (x.XVector - Vector3.xAxis).Magnitude + (x.YVector - Vector3.yAxis).Magnitude
		< (y.XVector - Vector3.xAxis).Magnitude + (y.YVector - Vector3.yAxis).Magnitude end)
end
local function huesosDe(malla)
	local t = {}
	for _, d in ipairs(malla:GetDescendants()) do if d:IsA("Bone") then table.insert(t, d) end end
	return t
end
function BV.rigDeMalla(malla)
	local ov = malla and malla:FindFirstChild("rivetRig")
	return ov and ov:IsA("ObjectValue") and ov.Value or nil
end
-- las mallas puestas en este rig
function BV.mallasDe(rig)
	local t = {}
	for _, d in ipairs(workspace:GetDescendants()) do
		if d:IsA("ObjectValue") and d.Name == "rivetRig" and d.Value == rig and d.Parent then table.insert(t, d.Parent) end
	end
	return t
end
-- el rig de Blender que más huesos comparte con esta malla
function BV.rigParaMalla(malla)
	local nombres = {}
	for _, b in ipairs(huesosDe(malla)) do nombres[b.Name] = true end
	local mejor, n = nil, 1
	for _, m in ipairs(workspace:GetDescendants()) do
		if m:IsA("Model") and m ~= malla and m:GetAttribute("rivetBlender") then
			local k = 0
			for nombre in pairs(motoresPorNombre(m)) do if nombres[nombre] then k += 1 end end
			if k > n then mejor, n = m, k end
		end
	end
	return mejor
end
function BV.mallaVincular(malla)
	if BV.vinculosMalla[malla] then for _, c in ipairs(BV.vinculosMalla[malla]) do c:Disconnect() end BV.vinculosMalla[malla] = nil end
	local rig = BV.rigDeMalla(malla)
	if not (rig and rig.Parent and malla.Parent) then return 0 end
	local mots = motoresPorNombre(rig)
	local lista = {}
	for _, b in ipairs(huesosDe(malla)) do
		local off, mo = b:GetAttribute("rivetOff"), mots[b.Name]
		if typeof(off) == "CFrame" and mo then table.insert(lista, { b = b, mo = mo, off = off, c1 = c1Descanso(mo) }) end
	end
	local prof = {}
	for _, x in ipairs(lista) do local n, p = 0, x.b.Parent while p and p:IsA("Bone") do n += 1 p = p.Parent end prof[x] = n end
	table.sort(lista, function(a, b) return prof[a] < prof[b] end)
	local pendiente = false
	local function pasar()
		pendiente = false
		if not (rig.Parent and malla.Parent) then return end
		local w = mundoRig(rig, false)
		local mundo = {}
		local function mundoHueso(b)
			if mundo[b] then return mundo[b] end
			local p = b.Parent
			local base = (p and p:IsA("Bone") and mundoHueso(p)) or (p and p:IsA("BasePart") and p.CFrame) or CFrame.identity
			local r = base * b.CFrame * b.Transform
			mundo[b] = r
			return r
		end
		for _, x in ipairs(lista) do
			local b = x.b
			if b.Parent and x.mo.Part1 then
				local meta = w(x.mo.Part1) * x.c1 * x.off
				local p = b.Parent
				local base = (p:IsA("Bone") and mundoHueso(p)) or (p:IsA("BasePart") and p.CFrame) or CFrame.identity
				local t = (base * b.CFrame):ToObjectSpace(meta)
				if b.Transform ~= t then b.Transform = t end
				mundo[b] = meta
			end
		end
	end
	local function pedir()
		if pendiente then return end
		pendiente = true
		task.defer(pasar)
	end
	local cs = {}
	for _, d in ipairs(rig:GetDescendants()) do
		if d:IsA("Motor6D") then
			table.insert(cs, d:GetPropertyChangedSignal("C1"):Connect(pedir))
			table.insert(cs, d:GetPropertyChangedSignal("C0"):Connect(pedir))
		end
	end
	local raiz = rig:FindFirstChild("HumanoidRootPart") or rig.PrimaryPart
	if raiz then table.insert(cs, raiz:GetPropertyChangedSignal("CFrame"):Connect(pedir)) end
	local function fuera()
		if not (rig.Parent and malla.Parent) then
			for _, c in ipairs(cs) do c:Disconnect() end
			BV.vinculosMalla[malla] = nil
		end
	end
	table.insert(cs, malla.AncestryChanged:Connect(fuera))
	table.insert(cs, rig.AncestryChanged:Connect(fuera))
	BV.vinculosMalla[malla] = cs
	pasar()
	BV._pasarMalla = BV._pasarMalla or setmetatable({}, { __mode = "k" })
	BV._pasarMalla[malla] = pasar
	return #lista
end
-- pone la malla en el rig. Regresa ok, info { huesos, sinPareja = {nombres}, escala, error medio } o false, motivo
function BV.mallaPoner(rig, malla)
	if not (malla and malla.Parent) then return false, "Elige en el Explorer la malla que importaste" end
	if malla:IsA("BasePart") then malla = malla:FindFirstAncestorOfClass("Model") or malla end
	if not malla:IsA("Model") then return false, "Elige el modelo de la malla que importaste" end
	rig = rig or BV.rigParaMalla(malla)
	if not (rig and rig.Parent) then return false, "No encontré tu rig de Blender en el lugar: ármalo primero (+ › Rig de Blender)" end
	if malla == rig or malla:IsDescendantOf(rig) or rig:IsDescendantOf(malla) then return false, "Elige la malla importada, no el rig" end
	local huesos = huesosDe(malla)
	if #huesos == 0 then return false, "Esa malla no trae huesos: sácala de Blender con rivet › Exportar malla para Studio" end
	if BV.rigDeMalla(malla) then BV.mallaQuitar(malla) end
	local mots = motoresPorNombre(rig)
	local pares, sinPareja = {}, {}
	for _, b in ipairs(huesos) do
		pcall(function() b.Transform = CFrame.identity end)
		if mots[b.Name] then table.insert(pares, { b = b, mo = mots[b.Name] }) else table.insert(sinPareja, b.Name) end
	end
	if #pares < 2 then return false, ("Los huesos de la malla no se llaman como las partes de %s"):format(rig.Name) end
	local rec = ChangeHistoryService:TryBeginRecording("rivet: malla de verdad")
	local wR = mundoRig(rig, true)
	local function puntos()
		local A, B = {}, {}
		for i, x in ipairs(pares) do
			A[i] = x.b.WorldPosition
			B[i] = (wR(x.mo.Part1) * c1Descanso(x.mo)).Position
		end
		return A, B
	end
	local function centro(t) local c = Vector3.zero for _, v in ipairs(t) do c += v end return c / #t end
	-- 1) tamaño
	local A, B = puntos()
	local ca, cb = centro(A), centro(B)
	local sa, sb = 0, 0
	for i = 1, #A do sa += (A[i] - ca).Magnitude ^ 2 sb += (B[i] - cb).Magnitude ^ 2 end
	local s = (sa > 1e-8 and sb > 1e-8) and math.sqrt(sb / sa) or 1
	if math.abs(s - 1) > 1e-3 then
		pcall(function() malla:ScaleTo(malla:GetScale() * s) end)
		A = puntos()
		ca = centro(A)
	end
	-- 2) giro (de 90 en 90) y lugar
	local mejor, err = CFrame.identity, math.huge
	for _, Q in ipairs(GIROS) do
		local e = 0
		for i = 1, #A do e += ((Q * (A[i] - ca)) - (B[i] - cb)).Magnitude ^ 2 end
		if e < err - 1e-6 then mejor, err = Q, e end
	end
	local T = CFrame.new(cb) * mejor * CFrame.new(-ca)
	malla:PivotTo(T * malla:GetPivot())
	A = puntos()
	local suma, tam = 0, math.sqrt(sb / #B)
	for i = 1, #A do suma += (A[i] - B[i]).Magnitude end
	local errMedio = suma / #A
	-- 3) cada Bone recuerda dónde está respecto a su parte del rig (en descanso)
	for _, x in ipairs(pares) do
		if typeof(x.mo:GetAttribute("rivetC1")) ~= "CFrame" then x.mo:SetAttribute("rivetC1", c1Descanso(x.mo)) end
		local J = wR(x.mo.Part1) * c1Descanso(x.mo)
		x.b:SetAttribute("rivetOff", J:ToObjectSpace(x.b.WorldCFrame))
	end
	local ov = Instance.new("ObjectValue")
	ov.Name = "rivetRig"
	ov.Value = rig
	ov.Parent = malla
	malla:SetAttribute("rivetMallaDe", rig.Name)
	-- el rig se vuelve invisible (se sigue agarrando); la malla no estorba al hacer clic
	for _, p in ipairs(rig:GetDescendants()) do
		if p:IsA("BasePart") and p.Name ~= "HumanoidRootPart" and p.Transparency < 1 then
			p:SetAttribute("rivetTranspAntes", p.Transparency)
			p.Transparency = 1
		end
	end
	for _, p in ipairs(malla:GetDescendants()) do
		if p:IsA("BasePart") then
			p:SetAttribute("rivetConsultaAntes", p.CanQuery)
			p.Anchored = true
			p.CanQuery = false
		end
	end
	local n = BV.mallaVincular(malla)
	if rec then ChangeHistoryService:FinishRecording(rec, Enum.FinishRecordingOperation.Commit) end
	return true, { huesos = n, sinPareja = sinPareja, escala = s, error = errMedio, tam = tam, malla = malla, rig = rig,
		alineada = errMedio <= math.max(0.05, tam * 0.15) }
end
function BV.mallaQuitar(malla)
	if BV.vinculosMalla[malla] then for _, c in ipairs(BV.vinculosMalla[malla]) do c:Disconnect() end BV.vinculosMalla[malla] = nil end
	local rig = BV.rigDeMalla(malla)
	for _, b in ipairs(huesosDe(malla)) do
		pcall(function() b.Transform = CFrame.identity end)
		b:SetAttribute("rivetOff", nil)
	end
	for _, p in ipairs(malla:GetDescendants()) do
		if p:IsA("BasePart") and p:GetAttribute("rivetConsultaAntes") ~= nil then
			p.CanQuery = p:GetAttribute("rivetConsultaAntes")
			p:SetAttribute("rivetConsultaAntes", nil)
		end
	end
	-- el rig se vuelve a ver si ya no le queda otra malla
	if rig and #BV.mallasDe(rig) <= 1 then
		for _, p in ipairs(rig:GetDescendants()) do
			if p:IsA("BasePart") and p:GetAttribute("rivetTranspAntes") ~= nil then
				p.Transparency = p:GetAttribute("rivetTranspAntes")
				p:SetAttribute("rivetTranspAntes", nil)
			end
		end
	end
	local ov = malla:FindFirstChild("rivetRig")
	if ov then ov:Destroy() end
	malla:SetAttribute("rivetMallaDe", nil)
	return true
end

return BV
