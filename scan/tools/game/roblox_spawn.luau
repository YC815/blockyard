local Players = game:GetService("Players")

-- Every character spawns at a random open spot on the map instead of a team base.
-- Candidates are the parts in Workspace.SpawnPoints (open floor, checked when the map was built).
-- A spot is safe when no living enemy is within SAFE_DISTANCE and no enemy can see it.
-- With fewer than MIN_CHOICES safe spots (crowded server), unseen spots MIN_DISTANCE away count too;
-- failing that, the spot farthest from the nearest enemy (preferring unseen ones) is used.
-- The team SpawnLocations still give the spawn protection forcefield.
local SAFE_DISTANCE = 45
local MIN_DISTANCE = 25
local MIN_CHOICES = 6
local CROWD_DISTANCE = 6
local EYE_HEIGHT = 1.5
local LIFT = 3

local random = Random.new()
local points: { Vector3 } = {}
for _, point in workspace.SpawnPoints:GetChildren() do
	if point:IsA("BasePart") then
		table.insert(points, point.Position)
	end
end

local rayParams = RaycastParams.new()
rayParams.FilterType = Enum.RaycastFilterType.Exclude
rayParams.RespectCanCollide = true

local function isEnemy(a: Player, b: Player): boolean
	return a.Neutral or b.Neutral or a.Team ~= b.Team
end

local function canSee(from: Vector3, to: Vector3): boolean
	return workspace:Raycast(from, to - from, rayParams) == nil
end

local function pickPoint(player: Player): Vector3?
	local enemies, others, characters = {}, {}, {}
	for _, other in Players:GetPlayers() do
		local character = other.Character
		local root = character and character:FindFirstChild("HumanoidRootPart")
		local humanoid = character and character:FindFirstChildOfClass("Humanoid")
		if character then
			table.insert(characters, character)
		end
		if other ~= player and root and humanoid and humanoid.Health > 0 then
			table.insert(others, root.Position)
			if isEnemy(player, other) then
				table.insert(enemies, root.Position + Vector3.new(0, EYE_HEIGHT, 0))
			end
		end
	end
	rayParams.FilterDescendantsInstances = characters

	local safe, near = {}, {}
	local fallback, fallbackScore = nil, -math.huge
	for _, point in points do
		local crowded = false
		for _, position in others do
			if (position - point).Magnitude < CROWD_DISTANCE then
				crowded = true
				break
			end
		end
		if crowded then
			continue
		end

		local nearest = math.huge
		for _, eye in enemies do
			nearest = math.min(nearest, (eye - point).Magnitude)
		end
		local seen = false
		local target = point + Vector3.new(0, LIFT + EYE_HEIGHT, 0)
		for _, eye in enemies do
			if canSee(eye, target) then
				seen = true
				break
			end
		end

		if not seen and nearest >= SAFE_DISTANCE then
			table.insert(safe, point)
		elseif not seen and nearest >= MIN_DISTANCE then
			table.insert(near, point)
		end
		local score = math.min(nearest, 1000) - if seen then 1000 else 0
		if score > fallbackScore then
			fallback, fallbackScore = point, score
		end
	end

	if #safe < MIN_CHOICES then
		table.move(near, 1, #near, #safe + 1, safe)
	end
	if #safe > 0 then
		return safe[random:NextInteger(1, #safe)]
	end
	return fallback
end

local function onCharacterAdded(player: Player, character: Model)
	character:WaitForChild("HumanoidRootPart")
	task.defer(function()
		local point = pickPoint(player)
		if point and character.Parent then
			local yaw = CFrame.Angles(0, random:NextNumber(0, 2 * math.pi), 0)
			character:PivotTo(CFrame.new(point + Vector3.new(0, LIFT, 0)) * yaw)
		end
	end)
end

local function onPlayerAdded(player: Player)
	player.CharacterAdded:Connect(function(character)
		onCharacterAdded(player, character)
	end)
	if player.Character then
		onCharacterAdded(player, player.Character)
	end
end

Players.PlayerAdded:Connect(onPlayerAdded)
for _, player in Players:GetPlayers() do
	onPlayerAdded(player)
end
